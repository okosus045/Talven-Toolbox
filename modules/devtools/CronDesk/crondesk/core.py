"""Five-field Vixie-style cron wall-clock occurrence calculation with zoneinfo."""
from __future__ import annotations

from dataclasses import dataclass,asdict
from datetime import date,datetime,timedelta,timezone
import heapq
import json
from pathlib import Path
import re
from typing import Callable
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

MAX_COUNT=1000
MAX_HORIZON_DAYS=3660
DAY_US=86_400_000_000
MONTH_NAMES={name:i+1 for i,name in enumerate(('JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'))}
DOW_NAMES={name:i for i,name in enumerate(('SUN','MON','TUE','WED','THU','FRI','SAT'))}
FIELD_SPECS=((0,59,{}),(0,23,{}),(1,31,{}),(1,12,MONTH_NAMES),(0,7,DOW_NAMES))
FIELD_NAMES=('minute','hour','day_of_month','month','day_of_week')
START_PATTERN=re.compile(r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?$')
ZONE_PATTERN=re.compile(r'^[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+\-]+)*$')


class Cancelled(Exception):pass


def checkpoint(cancelled):
    if cancelled():raise Cancelled()


@dataclass(frozen=True)
class Field:
    values:tuple[int,...]
    starts_with_star:bool


@dataclass(frozen=True)
class Cron:
    expression:str
    minute:Field
    hour:Field
    day_of_month:Field
    month:Field
    day_of_week:Field

    @property
    def day_rule(self)->str:return 'and_if_either_starts_star' if self.day_of_month.starts_with_star or self.day_of_week.starts_with_star else 'or_if_both_restricted'

    def date_matches(self,day:date)->bool:
        if day.month not in self.month.values:return False
        dom=day.day in self.day_of_month.values;dow=(day.weekday()+1)%7 in self.day_of_week.values
        return dom and dow if self.day_rule=='and_if_either_starts_star' else dom or dow

    def data(self):return {'expression':self.expression,'fields':{name:{'values':list(getattr(self,name).values),'starts_with_star':getattr(self,name).starts_with_star} for name in FIELD_NAMES},'day_rule':self.day_rule,'sunday_numbers':'0 and 7 normalize to 0'}


def parse_field(text:str,low:int,high:int,names:dict[str,int],field_name:str)->Field:
    def scalar(value):
        if value.upper() in names:return names[value.upper()]
        if not re.fullmatch(r'[0-9]{1,3}',value):raise ValueError(f'Invalid {field_name} value')
        number=int(value)
        if not low<=number<=high:raise ValueError(f'{field_name} must be {low}–{high}')
        return number
    if not text or len(text)>120:raise ValueError(f'Invalid {field_name} field')
    parts=text.split(',')
    if any(not p for p in parts) or len(parts)>60 or len(parts)>1 and any('*' in p for p in parts):raise ValueError(f'Invalid {field_name} list')
    values=set()
    for part in parts:
        if part.count('/')>1:raise ValueError(f'Invalid {field_name} step')
        base,sep,step_text=part.partition('/');step=1
        if sep:
            if not re.fullmatch(r'[0-9]{1,3}',step_text):raise ValueError(f'Invalid {field_name} step')
            step=int(step_text)
            if not 1<=step<=high-low+1:raise ValueError(f'Invalid {field_name} step width')
        if base=='*':a,b=low,high
        elif '-' in base:
            if base.count('-')!=1:raise ValueError(f'Invalid {field_name} range')
            first,last=base.split('-');a,b=scalar(first),scalar(last)
            if a>b:raise ValueError(f'Descending {field_name} ranges are unsupported')
        else:
            if sep:raise ValueError(f'{field_name}: steps require * or an explicit range')
            a=b=scalar(base)
        values.update(range(a,b+1,step))
    if field_name=='day_of_week' and 7 in values:values.remove(7);values.add(0)
    return Field(tuple(sorted(values)),text.startswith('*'))


def parse_cron(expression:str)->Cron:
    if not isinstance(expression,str) or len(expression)>256:raise ValueError('Cron expression too long')
    fields=expression.split()
    if len(fields)!=5:raise ValueError('Exactly five fields required: minute hour day-of-month month day-of-week; no command or seconds field')
    parsed=[parse_field(text,lo,hi,names,name) for text,(lo,hi,names),name in zip(fields,FIELD_SPECS,FIELD_NAMES)]
    return Cron(' '.join(fields),*parsed)


def load_zone(name:str)->ZoneInfo:
    if not isinstance(name,str) or len(name)>128 or not ZONE_PATTERN.fullmatch(name):raise ValueError('Explicit IANA timezone required, e.g. UTC or Europe/Berlin')
    try:return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError) as exc:raise ValueError('IANA timezone unavailable. Verify its name or install the optional tzdata package.') from exc


def wall_instants(local:datetime,zone:ZoneInfo)->tuple[tuple[datetime,datetime],...]:
    """Return all exact UTC instants that round-trip to a naive local wall time."""
    if local.tzinfo is not None:raise ValueError('Wall time must be naive')
    values={}
    for fold in (0,1):
        aware=local.replace(tzinfo=zone,fold=fold)
        try:utc=aware.astimezone(timezone.utc);roundtrip=utc.astimezone(zone)
        except (OverflowError,ValueError):continue
        if roundtrip.replace(tzinfo=None)==local:values[utc]=roundtrip
    return tuple(sorted(values.items(),key=lambda x:x[0]))


def parse_start(value:str,zone:ZoneInfo,fold:int|None=None)->datetime:
    if fold not in (None,0,1):raise ValueError('Fold must be 0 (earlier) or 1 (later)')
    if not isinstance(value,str) or not START_PATTERN.fullmatch(value):raise ValueError('Start must be ISO YYYY-MM-DDTHH:MM[:SS][offset], e.g. 2026-03-29T00:00:00+01:00')
    try:stamp=datetime.fromisoformat(value.removesuffix('Z')+'+00:00' if value.endswith('Z') else value)
    except ValueError as exc:raise ValueError('Invalid start date/time') from exc
    if stamp.tzinfo is not None:
        if fold is not None:raise ValueError('Explicit start offset already determines the instant; omit fold')
        try:
            utc=stamp.astimezone(timezone.utc);utc.astimezone(zone);return utc
        except (OverflowError,ValueError) as exc:raise ValueError('Start instant outside supported date range') from exc
    values=wall_instants(stamp,zone)
    if not values:raise ValueError('Local start time is skipped/nonexistent in this timezone; enter a valid time or explicit offset')
    if len(values)>1:
        if fold is None:raise ValueError('Local start time is ambiguous (repeated by timezone transition); specify fold 0 or 1, or an explicit offset')
        return values[fold][0]
    return values[0][0]


def _index(utc:datetime)->int:
    return ((utc.toordinal()-1)*DAY_US+(utc.hour*3600+utc.minute*60+utc.second)*1_000_000+utc.microsecond)


@dataclass(frozen=True)
class Occurrence:
    utc:str
    local:str
    fold:int
    ambiguous_wall_time:bool
    abbreviation:str|None


@dataclass(frozen=True)
class SearchResult:
    cron:Cron
    zone:str
    start_utc:str
    start_local:str
    inclusive:bool
    horizon_days:int
    requested_count:int
    occurrences:tuple[Occurrence,...]
    search_exhausted:bool
    examined_dates:int
    checked_wall_minutes:int
    skipped_wall_minutes_checked:int
    ambiguous_wall_minutes_checked:int

    def data(self):return {'schema':1,**self.cron.data(),'timezone':self.zone,'start_utc':self.start_utc,'start_local':self.start_local,'inclusive_start':self.inclusive,'horizon_days':self.horizon_days,'requested_count':self.requested_count,'occurrences':[asdict(o) for o in self.occurrences],'search_exhausted':self.search_exhausted,'examined_dates':self.examined_dates,'checked_wall_minutes':self.checked_wall_minutes,'skipped_wall_minutes_checked':self.skipped_wall_minutes_checked,'ambiguous_wall_minutes_checked':self.ambiguous_wall_minutes_checked,'dst_policy':'Exact local wall-minute instants: nonexistent wall times omitted; both distinct instants of repeated times included. Daemon behavior may differ. Counters describe checked dates, not all times in horizon.','note':'Offline calculation only; no task scheduled or executed.'}
    def to_json(self):return json.dumps(self.data(),indent=2,ensure_ascii=False)


def find_next(cron:Cron,zone:ZoneInfo,start:datetime,count:int=10,horizon_days:int=366,inclusive:bool=False,cancelled:Callable[[],bool]=lambda:False,progress:Callable[[int,int],None]=lambda *a:None)->SearchResult:
    if type(count)!=int or not 1<=count<=MAX_COUNT:raise ValueError('Next count must be 1–1000')
    if type(horizon_days)!=int or not 1<=horizon_days<=MAX_HORIZON_DAYS:raise ValueError('Horizon must be 1–3660 elapsed days')
    if start.tzinfo is None or start.utcoffset() is None:raise ValueError('Start must be an explicit instant')
    try:start=start.astimezone(timezone.utc);start_local=start.astimezone(zone)
    except (OverflowError,ValueError) as exc:raise ValueError('Start outside supported date range') from exc
    try:limit=start+timedelta(days=horizon_days)
    except OverflowError:limit=datetime.max.replace(tzinfo=timezone.utc)
    # Any valid datetime UTC offset is under 24 hours. Inspect one adjacent local
    # date at each end and keep the N earliest UTC instants globally in a max-heap.
    first=max(1,start.date().toordinal()-1);last=min(date.max.toordinal(),limit.date().toordinal()+1)
    heap=[];examined=checked=skipped=ambiguous=0
    for ordinal in range(first,last+1):
        checkpoint(cancelled)
        # Earliest possible UTC instant on a future local date is local midnight
        # minus 24 hours. Once this is later than Nth best, no future day can improve it.
        if len(heap)>=count and (ordinal-2)*DAY_US > -heap[0][0]:break
        day=date.fromordinal(ordinal);examined+=1
        if examined%32==0:progress(examined,last-first+1)
        if not cron.date_matches(day):continue
        for hour in cron.hour.values:
            for minute in cron.minute.values:
                if checked%128==0:checkpoint(cancelled)
                checked+=1;local=datetime(day.year,day.month,day.day,hour,minute);instants=wall_instants(local,zone)
                if not instants:skipped+=1;continue
                if len(instants)>1:ambiguous+=1
                for utc,aware in instants:
                    if utc<start or not inclusive and utc==start or utc>limit:continue
                    index=_index(utc);item=(-index,utc,aware,len(instants)>1)
                    if len(heap)<count:heapq.heappush(heap,item)
                    elif index < -heap[0][0]:heapq.heapreplace(heap,item)
    checkpoint(cancelled)
    values=sorted(heap,key=lambda item:item[1]);occurrences=tuple(Occurrence(utc.isoformat(),aware.isoformat(),aware.fold,repeated,aware.tzname()) for _,utc,aware,repeated in values)
    return SearchResult(cron,zone.key,start.isoformat(),start_local.isoformat(),inclusive,horizon_days,count,occurrences,len(occurrences)<count,examined,checked,skipped,ambiguous)


def export_new(path:Path|str,result:SearchResult)->None:
    with Path(path).open('x',encoding='utf-8') as handle:handle.write(result.to_json()+'\n')

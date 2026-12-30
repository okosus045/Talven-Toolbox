"""Deterministic human-readable schedule and occurrence explanations."""
from .core import Cron,SearchResult

MONTH_EN=('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec')
MONTH_RU=('янв','фев','мар','апр','май','июн','июл','авг','сен','окт','ноя','дек')
DOW_EN=('Sun','Mon','Tue','Wed','Thu','Fri','Sat')
DOW_RU=('Вс','Пн','Вт','Ср','Чт','Пт','Сб')
DST_NOTE=('Exact local wall-minute instants: nonexistent times are skipped, both distinct instants of repeated times included. Real cron daemon DST behavior may differ.','Точные моменты локальных минут: несуществующее время пропускается, оба разных момента повторяющегося времени включаются. Реальное поведение cron при DST может отличаться.')
RULE_AND=('DOM and DOW are combined with AND when either field syntactically begins with * (including */step).','DOM и DOW объединяются И, если хотя бы одно поле синтаксически начинается с * (включая */шаг).')
RULE_OR=('DOM and DOW are combined with OR when neither field begins with * (Vixie-style).','DOM и DOW объединяются ИЛИ, если ни одно поле не начинается с * (логика Vixie).')


def describe(cron:Cron,language:str)->str:
    ru=int(language=='ru');minutes=cron.minute.values;hours=cron.hour.values
    if len(minutes)==60 and len(hours)==24:timing=('Every minute','Каждую минуту')[ru]
    elif len(minutes)==1 and len(hours)==1:timing=('At ','В ')[ru]+f'{hours[0]:02}:{minutes[0]:02}'
    elif len(hours)==24:timing=('Every hour at minute(s) ','Каждый час в минуты ')[ru]+', '.join(f'{v:02}' for v in minutes)
    elif len(minutes)==60:timing=('Every minute of hour(s) ','Каждую минуту в часы ')[ru]+', '.join(f'{v:02}' for v in hours)
    else:timing=('At minute(s) ','В минуты ')[ru]+', '.join(f'{v:02}' for v in minutes)+(' of hour(s) ',' часов ')[ru]+', '.join(f'{v:02}' for v in hours)
    months=('all months','все месяцы')[ru] if len(cron.month.values)==12 else ', '.join((MONTH_RU if ru else MONTH_EN)[v-1] for v in cron.month.values)
    dom=('all calendar day numbers','все числа месяца')[ru] if len(cron.day_of_month.values)==31 else ', '.join(map(str,cron.day_of_month.values))
    dow=('all weekdays','все дни недели')[ru] if len(cron.day_of_week.values)==7 else ', '.join((DOW_RU if ru else DOW_EN)[v] for v in cron.day_of_week.values)
    rule=RULE_AND if cron.day_rule=='and_if_either_starts_star' else RULE_OR
    return '\n'.join([cron.expression,timing,('Months: ','Месяцы: ')[ru]+months,('Day of month: ','Числа месяца: ')[ru]+dom,('Day of week: ','Дни недели: ')[ru]+dow,rule[ru],('Sunday 0 and 7 are equivalent.','Воскресенье 0 и 7 равнозначны.')[ru]])


def result_text(result:SearchResult,language:str)->str:
    ru=int(language=='ru');lines=[describe(result.cron,language),'',('Timezone: ','Часовой пояс: ')[ru]+result.zone,('Start (local): ','Начало (локальное): ')[ru]+result.start_local,('Start included only if requested: ','Включение начала: ')[ru]+str(result.inclusive),('Found: ','Найдено: ')[ru]+f'{len(result.occurrences)}/{result.requested_count}'+(' within ',' в пределах ')[ru]+str(result.horizon_days)+(' elapsed days',' суток')[ru]]
    for i,o in enumerate(result.occurrences,1):lines.append(f'{i:3}. {o.local} | UTC {o.utc}'+(f' | fold={o.fold}' if o.ambiguous_wall_time else '')+(f' | {o.abbreviation}' if o.abbreviation else ''))
    if result.search_exhausted:lines.append(('Fewer occurrences found within the bounded horizon or representable date range.','В пределах заданного горизонта или диапазона дат найдено меньше моментов.')[ru])
    lines.append(('Examined local dates: ','Проверено локальных дат: ')[ru]+str(result.examined_dates)+(' · matching wall minutes checked: ',' · проверено подходящих локальных минут: ')[ru]+str(result.checked_wall_minutes))
    lines.append(('Skipped / ambiguous wall minutes among checked dates: ','Пропущенные / неоднозначные минуты среди проверенных дат: ')[ru]+f'{result.skipped_wall_minutes_checked} / {result.ambiguous_wall_minutes_checked}')
    lines.extend([DST_NOTE[ru],('No jobs scheduled or executed.','Задачи не создавались и не запускались.')[ru]])
    return '\n'.join(lines)

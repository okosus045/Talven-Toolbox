#!/usr/bin/env python3
"""Read-only batch filename preview and cross-platform collision audit."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import string
import sys
import threading
import unicodedata
from typing import Optional, Callable

VERSION='0.1.0'
MODES=('normalize','lowercase','slug','spaces','pattern','date-number')
DEFAULT_PATTERN='{date}-{n:03d}{ext}'
RESERVED={'CON','PRN','AUX','NUL','CONIN$','CONOUT$'} | {f'{p}{i}' for p in ('COM','LPT') for i in '123456789¹²³'}
INVALID_WIN=set('<>:"/\\|?*')
MAX_ENTRIES=200_000

class Cancelled(Exception): pass

@dataclass(frozen=True)
class Entry:
    relative:str
    name:str
    parent:str
    kind:str
    mtime:float|None


def issue(code:str,message:str,severity='error')->dict:
    return {'code':code,'message':message,'severity':severity}


def canonical_name(name:str)->str:
    # Conservative common denominator, not a perfect model of every filesystem.
    return unicodedata.normalize('NFC',unicodedata.normalize('NFC',name).casefold()).rstrip(' .')


def canonical_path(path:str)->tuple[str,...]:
    return tuple(canonical_name(part) for part in path.split('/') if part)


def check_name(name:str)->list[dict]:
    issues=[]
    if name in ('','.','..'):issues.append(issue('empty-name','Name must not be empty, dot or dot-dot.'))
    if any(ch in INVALID_WIN or ord(ch)<32 for ch in name):issues.append(issue('invalid-windows-character','Name contains a Windows-forbidden character or control character.'))
    if name.endswith((' ','.')):issues.append(issue('trailing-space-dot','Windows names may not end with a space or dot.'))
    base=name.split('.',1)[0].rstrip(' .').upper()
    if base in RESERVED:issues.append(issue('reserved-windows-name','Reserved Windows device name, even with an extension.'))
    try:
        units=len(name.encode('utf-16-le'))//2;utf8=len(name.encode('utf-8'))
        if units>255:issues.append(issue('windows-component-length','More than 255 UTF-16 code units.'))
        if utf8>255:issues.append(issue('unix-component-length','More than 255 UTF-8 bytes (common Unix filename limit).'))
    except UnicodeEncodeError:issues.append(issue('invalid-unicode','Filename cannot be encoded as standard Unicode.'))
    if name!=unicodedata.normalize('NFC',name):issues.append(issue('not-nfc','Filename differs from NFC normalization; some filesystems normalize names.', 'warning'))
    if any(unicodedata.category(ch).startswith('C') for ch in name):issues.append(issue('invisible-control','Filename contains invisible/control formatting characters.', 'warning'))
    return issues


def reparse(attrs:os.stat_result)->bool:
    return stat.S_ISLNK(attrs.st_mode) or bool(getattr(attrs,'st_file_attributes',0)&0x400)


def root_path(path:Path)->Path:
    if not path.is_dir():raise ValueError('Choose an existing folder.')
    if reparse(path.lstat()):raise ValueError('Selected directory cannot be a symbolic link or junction.')
    root=path.resolve()
    if root==Path(root.anchor):raise ValueError('Choose a specific folder, not an entire drive/system root.')
    return root


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():raise Cancelled('Preview cancelled')


def scan(root:Path,recursive:bool,include_hidden:bool,limit:int,cancel=None,progress=None)->tuple[list[Entry],list[dict]]:
    entries=[];problems=[];root_dev=root.stat().st_dev;stack=[(root,'')]
    while stack:
        check_cancel(cancel);directory,parent=stack.pop()
        try:
            attrs=directory.lstat()
            if reparse(attrs) or not stat.S_ISDIR(attrs.st_mode) or attrs.st_dev!=root_dev:
                problems.append(issue('directory-unavailable',f'Directory not traversed: {parent or "."}'));continue
            # Bound enumeration too, rather than creating an unbounded sorted iterator.
            children=[]
            with os.scandir(directory) as iterator:
                for child in iterator:
                    check_cancel(cancel)
                    if len(entries)+len(children)>=limit:
                        problems.append(issue('entry-limit',f'Entry limit {limit} reached. Preview is incomplete.'))
                        return entries,problems
                    children.append(child.name)
        except OSError:
            problems.append(issue('directory-unreadable',f'Could not list directory: {parent or "."}'));continue
        for name in sorted(children,key=lambda x:(canonical_name(x),x)):
            check_cancel(cancel);p=directory/name;relative=f'{parent}/{name}' if parent else name
            try:
                attrs=p.lstat()
                if reparse(attrs):kind='link'
                elif attrs.st_dev!=root_dev:kind='other-volume'
                elif stat.S_ISDIR(attrs.st_mode):kind='directory'
                elif stat.S_ISREG(attrs.st_mode):kind='file'
                else:kind='special'
                mtime=attrs.st_mtime
            except OSError:kind='unreadable';mtime=None
            entries.append(Entry(relative,name,parent,kind,mtime))
            if kind=='directory' and recursive and (include_hidden or not name.startswith('.')):stack.append((p,relative))
            elif kind in ('unreadable','other-volume'):
                problems.append(issue('entry-unavailable',f'Entry could not be inspected: {relative}'))
            elif recursive and kind=='link':
                problems.append(issue('link-skipped',f'Link/junction not traversed: {relative}', 'warning'))
            if progress and len(entries)%128==1:progress(len(entries))
    return entries,problems


def clean_stem(stem:str,mode:str)->str:
    stem=unicodedata.normalize('NFC',stem)
    if mode=='normalize':
        # Preserve readable letters; replace forbidden/control chars with underscore.
        stem=''.join('_' if c in INVALID_WIN or ord(c)<32 or unicodedata.category(c).startswith('C') else c for c in stem)
        return re.sub(r'\s+',' ',stem).strip(' .')
    if mode=='lowercase':return stem.lower()
    if mode=='spaces':return re.sub(r'\s+','_',stem.strip())
    if mode=='slug':
        text=''.join(c.lower() if c.isalnum() else '-' for c in stem)
        return re.sub('-+','-',text).strip('-')
    raise ValueError('Unknown naming mode.')


def split_name(name:str)->tuple[str,str]:
    # Last extension, including dot; dotfiles have no extension.
    p=Path(name);return p.stem,p.suffix


def validate_pattern(pattern:str)->None:
    if not pattern or len(pattern)>1024:raise ValueError('Pattern must contain 1–1024 characters.')
    try:parts=list(string.Formatter().parse(pattern))
    except ValueError as exc:raise ValueError('Invalid template braces.') from exc
    for _,field,fmt,conversion in parts:
        if field is None:continue
        if field not in {'name','stem','ext','n','date'} or conversion is not None:
            raise ValueError('Use only {name}, {stem}, {ext}, {n}, {date}; no conversions or attribute access.')
        if fmt and not (field=='n' and re.fullmatch(r'0?[1-9][0-9]?d',fmt) and int(fmt[:-1])<=32):
            raise ValueError('Only number widths up to 32 are allowed (e.g. {n:03d}).')


def proposed_name(entry:Entry,mode:str,n:int,pattern:str,forced_date:Optional[str])->str:
    stem,ext=split_name(entry.name)
    if mode in ('pattern','date-number'):
        fmt=DEFAULT_PATTERN if mode=='date-number' else pattern
        try:day=forced_date or datetime.fromtimestamp(entry.mtime,timezone.utc).date().isoformat()
        except (OverflowError,TypeError,ValueError,OSError) as exc:raise ValueError('File timestamp cannot be interpreted; set an explicit date.') from exc
        return fmt.format(name=entry.name,stem=stem,ext=ext,n=n,date=day)
    return clean_stem(stem,mode)+ext


def validate_date(value:Optional[str])->Optional[str]:
    if value is None or value=='':return None
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('Date must be YYYY-MM-DD.')
    try:return date.fromisoformat(value).isoformat()
    except ValueError as exc:raise ValueError('Date is not a valid calendar day.') from exc


def make_plan(root:Path,mode='normalize',pattern=DEFAULT_PATTERN,match='*',recursive=False,include_hidden=False,
              start=1,forced_date=None,limit=MAX_ENTRIES,cancel=None,progress=None)->dict:
    root=root_path(root)
    if mode not in MODES:raise ValueError('Unknown naming mode.')
    if not 0<=start<=1_000_000_000:raise ValueError('Start index must be 0–1,000,000,000.')
    if not 1<=limit<=1_000_000:raise ValueError('Entry limit must be 1–1,000,000.')
    if not match or len(match)>1024:raise ValueError('Match pattern must contain 1–1024 characters.')
    forced_date=validate_date(forced_date)
    if mode=='pattern':validate_pattern(pattern)
    entries,global_issues=scan(root,recursive,include_hidden,limit,cancel,progress)
    existing=defaultdict(list)
    dir_keys=defaultdict(list)
    for e in entries:
        existing[canonical_path(e.relative)].append(e)
        if e.kind=='directory':dir_keys[canonical_path(e.relative)].append(e.relative)
    selected=sorted((e for e in entries if e.kind=='file' and (include_hidden or not e.name.startswith('.')) and fnmatch.fnmatchcase(e.name,match)),key=lambda e:(canonical_path(e.relative),e.relative))
    rows=[];proposals=defaultdict(list)
    for i,e in enumerate(selected,start):
        check_cancel(cancel)
        try:
            new=proposed_name(e,mode,i,pattern,forced_date)
            issues=check_name(new)
        except (ValueError,TypeError) as err:
            new=e.name;issues=[issue('template-error',str(err))]
        dest=f'{e.parent}/{new}' if e.parent else new
        # Any invalid component is only displayed, never used to open/create a path.
        row={'original':e.relative,'proposed':dest,'changed':dest!=e.relative,'issues':issues}
        rows.append(row)
        if not any(x['code'] in ('invalid-windows-character','empty-name') for x in issues):
            proposals[canonical_path(dest)].append(row)
        key=canonical_path(e.relative);destkey=canonical_path(dest)
        collisions=[x for x in existing.get(destkey,[]) if x.relative!=e.relative]
        if collisions:
            row['issues'].append(issue('existing-destination','Destination conflicts with existing entry/entries: '+', '.join(x.relative for x in collisions[:3]) + ('…' if len(collisions)>3 else '')))
        if row['changed'] and key==destkey:
            row['issues'].append(issue('spelling-only','Case/NFC/trailing spelling-only rename may require a temporary name in a future apply step.','warning'))
        parts=e.parent.split('/') if e.parent else []
        if any(len(dir_keys[tuple(canonical_name(p) for p in parts[:j])])>1 for j in range(1,len(parts)+1)):
            row['issues'].append(issue('parent-collision','Parent directory names collide under case/NFC rules.'))
        for part in parts:
            if any(x['severity']=='error' for x in check_name(part)):
                row['issues'].append(issue('parent-not-portable','Existing parent directory has a non-portable name.'));break
    for key,group in proposals.items():
        if len(group)>1:
            for row in group:
                row['issues'].append(issue('planned-collision',f'{len(group)} proposed names collide under case/NFC rules.'))
    for row in rows:
        if any(x['severity']=='error' for x in row['issues']):row['status']='blocked'
        elif row['issues']:row['status']='warning'
        elif row['changed']:row['status']='ready'
        else:row['status']='unchanged'
    counts=dict(Counter(row['status'] for row in rows))
    safe=bool(rows) and not any(x['severity']=='error' for x in global_issues) and not counts.get('blocked')
    # This is an explanatory inverse only, not commands; blocked plans have no inverse list.
    reverse=[{'original':r['proposed'],'proposed':r['original']} for r in reversed(rows) if r['changed']] if safe else []
    return {'format':'renameplan-preview-1','version':VERSION,'preview_only':True,'mode':mode,
            'pattern':DEFAULT_PATTERN if mode=='date-number' else pattern if mode=='pattern' else None,
            'match':match,'recursive':recursive,'include_hidden':include_hidden,'start':start,'fixed_date':forced_date,
            'entries_examined':len(entries),'counts':counts,'global_issues':global_issues,'rows':rows,
            'collision_free_preview':safe,'reverse_preview':reverse}


def write_report(root:Path,path:Path,report:dict):
    root=root_path(root);destination=path.expanduser().absolute().resolve()
    try:relative=destination.is_relative_to(root)
    except ValueError:relative=False
    if relative:raise ValueError('Choose report output outside the previewed folder.')
    # Exclusive creation: never overwrite existing reports or files.
    with path.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=True,indent=2);f.write('\n')


def printable(value:str)->str:
    return ''.join(c if not unicodedata.category(c).startswith('C') else f'\\u{ord(c):04x}' for c in value)


def main(argv=None):
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=VERSION)
    p.add_argument('--folder',required=True,type=Path);p.add_argument('--mode',choices=MODES,default='normalize')
    p.add_argument('--pattern',default=DEFAULT_PATTERN,help='Output template for pattern mode; fields: name, stem, ext, n, date')
    p.add_argument('--match',default='*',help='Case-sensitive glob matching original basename');p.add_argument('--recursive',action='store_true');p.add_argument('--include-hidden',action='store_true')
    p.add_argument('--start',type=int,default=1);p.add_argument('--date',help='Fixed YYYY-MM-DD date, instead of file mtime in UTC');p.add_argument('--max-entries',type=int,default=MAX_ENTRIES)
    p.add_argument('--report',type=Path,help='Create a new JSON preview locally outside the selected folder; include relative names')
    args=p.parse_args(argv)
    try:
        result=make_plan(args.folder,args.mode,args.pattern,args.match,args.recursive,args.include_hidden,args.start,args.date,args.max_entries)
        print('PREVIEW ONLY — no renaming performed.')
        print(' · '.join(f'{k}: {v}' for k,v in sorted(result['counts'].items())) or 'No matching regular files')
        for x in result['global_issues']:print(f'[{x["severity"]}] {printable(x["message"])}')
        for row in result['rows']:
            print(f'[{row["status"]}] {printable(row["original"])} -> {printable(row["proposed"])}')
            for x in row['issues']:print('  '+printable(x['message']))
        if args.report:write_report(args.folder,args.report,result)
        return 0 if result['collision_free_preview'] else 1
    except (ValueError,OSError) as err:print('RenamePlan: '+str(err),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130

if __name__=='__main__':raise SystemExit(main())

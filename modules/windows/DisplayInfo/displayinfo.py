#!/usr/bin/env python3
"""Read-only display reports and explicitly selected EDID inspection."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import threading
import time

VERSION='0.1.0'

class Cancelled(Exception):pass
EDID_HEADER=b'\x00\xff\xff\xff\xff\xff\xff\x00'
MAX_EDID=32768
LIMIT_MODES=512
CAPABILITIES={'measured_actual_refresh_hz':None,'measured_response_time_ms':None,'hdr_active':None,'vrr_active':None,'panel_brightness_nits':None,'physical_display_latency_ms':None}
XHEAD=re.compile(r'^([A-Za-z0-9._-]{1,64})\s+(connected|disconnected|unknown connection)(?:\s+primary)?(?:\s+(\d{1,5})x(\d{1,5})([+-]\d+)([+-]\d+))?')
XMODE=re.compile(r'^\s+(\d{1,5})x(\d{1,5})(i?)(?:\s+)(.+)$')
RATE=re.compile(r'^(\d{1,4}(?:\.\d+)?)([+*]*)$')
SIZE_MM=re.compile(r'(\d{1,5})mm\s+x\s+(\d{1,5})mm')


def parse_xrandr(text:str)->list[dict]:
    rows=[];current=None;seen_modes=set()
    for line in text.splitlines():
        header=XHEAD.match(line)
        if header:
            if len(rows)>=64:break
            name,status,w,h,x,y=header.groups();size=SIZE_MM.search(line)
            geometry={'x':int(x),'y':int(y),'width':int(w),'height':int(h)} if w and h else None
            current={'label':name,'source':'Xrandr session','status':status,'primary':bool(re.search(r'\bprimary\b',line)),
                     'current_mode':None,'desktop_geometry':geometry,'scale_percent':None,'scale_evidence':None,
                     'physical_size_mm':[int(size.group(1)),int(size.group(2))] if size and all(int(v)>0 for v in size.groups()) else None,
                     'advertised_modes':[]}
            rows.append(current);seen_modes=set();continue
        match=XMODE.match(line)
        if current is None or not match or current['status']!='connected':continue
        w,h,interlaced,rest=match.groups()
        for token in rest.split():
            m=RATE.fullmatch(token)
            if not m:continue
            hz=float(m.group(1));flags=m.group(2)
            if hz<=0:continue
            item={'width':int(w),'height':int(h),'refresh_hz':hz,'interlaced':bool(interlaced),'preferred': '+' in flags}
            key=(item['width'],item['height'],hz,item['interlaced'])
            if len(current['advertised_modes'])<LIMIT_MODES and key not in seen_modes:
                current['advertised_modes'].append(item);seen_modes.add(key)
            if '*' in flags:current['current_mode']={k:v for k,v in item.items() if k!='preferred'}
    return rows


def readsmall(path:Path,limit:int=65536)->str|None:
    try:
        with path.open('rb') as f:data=f.read(limit+1)
        if len(data)>limit:return None
        return data.decode('ascii',errors='strict').strip()
    except (OSError,UnicodeError):return None


def read_sysfs(root:Path=Path('/sys/class/drm'))->list[dict]:
    rows=[]
    try:children=sorted(root.iterdir(),key=lambda p:p.name)
    except OSError:return rows
    for p in children:
        if len(rows)>=64:break
        if not re.fullmatch(r'card\d+-[A-Za-z0-9._-]{1,64}',p.name):continue
        status=readsmall(p/'status',128)
        if status not in ('connected','disconnected','unknown'):continue
        enabled=readsmall(p/'enabled',128)
        modes=[];seen=set();text=readsmall(p/'modes') or ''
        for line in text.splitlines():
            m=re.fullmatch(r'(\d{1,5})x(\d{1,5})',line.strip())
            if not m:continue
            pair=tuple(map(int,m.groups()))
            if pair[0] and pair[1] and pair not in seen:
                seen.add(pair);modes.append({'width':pair[0],'height':pair[1],'refresh_hz':None,'interlaced':None})
            if len(modes)>=LIMIT_MODES:break
        # Never read connector EDID, identifier/serial attributes, or write sysfs.
        rows.append({'label':p.name,'source':'Linux DRM sysfs','status':status,'primary':None,'current_mode':None,'desktop_geometry':None,
                     'scale_percent':None,'scale_evidence':None,'physical_size_mm':None,'link_enabled':enabled if enabled in ('enabled','disabled') else None,
                     'advertised_modes':modes})
    return rows


def live_report()->dict:
    displays=[];kernel=[];notes=[]
    if sys.platform.startswith('win'):
        try:
            from win32_display import collect
            displays,notes=collect()
        except (OSError,AttributeError,ImportError):notes.append('Windows display APIs unavailable in this session.')
        platform='Windows'
    elif sys.platform.startswith('linux'):
        platform='Linux';exe=shutil.which('xrandr')
        if exe and os.environ.get('DISPLAY'):
            try:
                result=subprocess.run([exe,'--current','--query'],capture_output=True,timeout=4,env=dict(os.environ,LC_ALL='C'),check=False)
                if result.returncode==0 and len(result.stdout)<=1024*1024:displays=parse_xrandr(result.stdout.decode('utf-8',errors='replace'))
                else:notes.append('Xrandr query unavailable or too large; raw output not retained.')
            except (OSError,subprocess.TimeoutExpired):notes.append('Xrandr query unavailable or timed out.')
        else:notes.append('No xrandr/X11 session available.')
        kernel=read_sysfs()
        if kernel:notes.append('DRM sysfs lists connector state and mode names, not active mode timing, refresh or scaling.')
        if displays:notes.append('Xrandr shows the current X11/Xwayland session view, not necessarily native physical output. Reported rates are not measured.')
        if os.environ.get('XDG_SESSION_TYPE','').lower()=='wayland':notes.append('Wayland compositor scaling/native modes are not directly queried; Xwayland may report virtual outputs.')
        if displays and kernel:notes.append('Session outputs and kernel connectors are independent evidence. IDs are not assumed to map one-to-one.')
    else:platform='Unsupported';notes.append('Live reporting is implemented only for Windows and Linux; selected EDID inspection remains available.')
    if not displays and not kernel:notes.append('No display information available in this session; this is not proof no physical displays exist.')
    return {'version':VERSION,'source':'live','platform':platform,'session_displays':displays,'kernel_connectors':kernel,'unknown_capabilities':dict(CAPABILITIES),'notes':notes,
            'privacy':'No device serials, raw EDID, registry identifiers or free-text monitor descriptors collected.'}


def make_dtd(block:bytes,source:str)->dict|None:
    if len(block)!=18:return None
    clock=int.from_bytes(block[:2],'little')*10_000
    if clock==0:return None # text/range descriptor: no raw bytes emitted
    ha=block[2]+((block[4]&0xf0)<<4);hb=block[3]+((block[4]&0x0f)<<8)
    va=block[5]+((block[7]&0xf0)<<4);vb=block[6]+((block[7]&0x0f)<<8)
    if not all((ha,hb,va,vb)):return None
    interlaced=bool(block[17]&0x80)
    refresh=round(clock/((ha+hb)*(va+vb)),3) if not interlaced else None
    return {'width':ha,'height':va,'interlaced':interlaced,'nominal_refresh_hz':refresh,'pixel_clock_mhz':clock/1_000_000,
            'source':source,'note':'Interlaced descriptor: encoded active lines shown; full frame/field rate not derived.' if interlaced else 'Calculated from declared pixel clock and totals, not measured.'}


def parse_edid(data:bytes)->dict:
    warnings=[];errors=[];blocks=[]
    report={'version':VERSION,'source':'selected EDID','byte_count':len(data),'valid_length':128<=len(data)<=MAX_EDID and len(data)%128==0,
            'header_valid':data[:8]==EDID_HEADER,'block_checksums':blocks,'expected_bytes':None,'base':None,'detailed_timings':[],
            'standard_timings':[],'extensions':[],'unknown_capabilities':dict(CAPABILITIES),'errors':errors,'notes':warnings,
            'privacy':'Serial number, text descriptors and raw EDID bytes omitted.'}
    if len(data)>MAX_EDID:
        errors.append('File exceeds the maximum EDID block count.');report['valid']=False;return report
    if not report['valid_length']:errors.append('EDID requires one or more complete 128-byte blocks.')
    if not report['header_valid']:errors.append('Base EDID header is invalid or absent.')
    for i in range(len(data)//128):
        block=data[i*128:(i+1)*128];ok=sum(block)%256==0;blocks.append({'block':i,'checksum_valid':ok})
        if not ok:errors.append(f'Block {i} checksum is invalid.')
    if len(data)<128:
        report['valid']=False;return report
    base=data[:128];expected=(base[126]+1)*128;report['expected_bytes']=expected
    if expected!=len(data):errors.append(f'Extension count declares {expected} total bytes, but file contains {len(data)}.')
    if report['header_valid'] and blocks[0]['checksum_valid']:
        code=int.from_bytes(base[8:10],'big');letters=[(code>>10)&31,(code>>5)&31,code&31];manufacturer=''.join(chr(64+x) for x in letters) if all(1<=x<=26 for x in letters) else None
        major,minor=base[18],base[19];digital=bool(base[20]&0x80);depth_code=(base[20]>>4)&7
        depth={1:6,2:8,3:10,4:12,5:14,6:16}.get(depth_code) if digital and major==1 and minor>=4 else None
        report['base']={'manufacturer_code':manufacturer,'product_code_hex':f'{int.from_bytes(base[10:12],"little"):04X}',
                        'edid_version':f'{major}.{minor}','input_signal':'digital' if digital else 'analog','declared_bits_per_color':depth,
                        'physical_size_mm':[base[21]*10,base[22]*10] if base[21] and base[22] else None,
                        'declared_extension_count':base[126]}
        if major!=1 or minor>4:warnings.append('Unexpected EDID version; detailed/standard timing interpretation skipped.')
        else:
            for i in range(4):
                dtd=make_dtd(base[54+i*18:72+i*18],f'Base detailed descriptor {i+1}')
                if dtd:report['detailed_timings'].append(dtd)
            for i in range(8):
                a,b=base[38+i*2:40+i*2]
                if (a,b)==(1,1) or a<2:continue
                width=(a+31)*8;aspect=(b>>6)&3
                ar=({0:16/10,1:4/3,2:5/4,3:16/9} if minor>=3 else {0:1,1:4/3,2:5/4,3:16/9})[aspect]
                report['standard_timings'].append({'width':width,'height':round(width/ar),'nominal_refresh_hz':(b&63)+60,'source':'Base standard timing','note':'Derived from EDID aspect/rate code; advertised, not active.'})
        # Only parse declared, checksum-valid CTA detailed timings; no unsupported capability claims.
        for i in range(1,min(base[126]+1,len(blocks))):
            ext=data[i*128:(i+1)*128];tag=ext[0];info={'block':i,'tag_hex':f'{tag:02X}','kind':{2:'CTA extension',0x70:'DisplayID extension'}.get(tag,'Other extension'),'checksum_valid':blocks[i]['checksum_valid']}
            report['extensions'].append(info)
            if not info['checksum_valid']:continue
            if tag==2 and major==1 and minor<=4:
                offset=ext[2]
                if offset==0:continue
                if not 4<=offset<=127:errors.append(f'CTA block {i} detailed timing offset outside valid range.');continue
                for pos in range(offset,110,18):
                    # No data block/VIC/HDR/VRR decoding; only complete 18-byte descriptors before checksum.
                    if pos+18>127:break
                    dtd=make_dtd(ext[pos:pos+18],f'CTA block {i} detailed descriptor')
                    if dtd:report['detailed_timings'].append(dtd)
    warnings.append('Checksums validate block arithmetic only, not hardware identity or complete semantic correctness.')
    warnings.append('EDID timings are declarations, not current configuration or measured panel performance.')
    warnings.append('Only base standard/detailed and CTA detailed timings parsed. Other modes, HDR/VRR, CTA data blocks and DisplayID capabilities are unknown.')
    report['valid']=not errors
    return report


def inspect_file(path:Path)->dict:
    s=path.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_size>MAX_EDID:raise ValueError('Select a regular EDID binary no larger than 32768 bytes.')
    with path.open('rb') as f:data=f.read(MAX_EDID+1)
    return parse_edid(data)


def report_text(report:dict)->str:
    if report['source']=='selected EDID':
        base=report['base'];lines=[f"EDID validation: {'PASS' if report['valid'] else 'FAIL'} ({report['byte_count']} bytes)"]
        if base:
            lines.extend(f'{k}: {v if v is not None else "unknown"}' for k,v in base.items())
        for x in report['block_checksums']:lines.append(f"Block {x['block']} checksum: {'valid' if x['checksum_valid'] else 'invalid'}")
        for x in report['detailed_timings']+report['standard_timings']:
            lines.append(f"  {x['width']}x{x['height']} @ {x['nominal_refresh_hz'] if x['nominal_refresh_hz'] is not None else 'unknown'} Hz declared · {x['source']}")
        lines.extend('ERROR: '+x for x in report['errors'])
    else:
        lines=[report['platform']+' read-only display report']
        for d in report['session_displays']+report['kernel_connectors']:
            mode=d['current_mode'];m=f"{mode['width']}x{mode['height']} @ {mode['refresh_hz'] if mode['refresh_hz'] is not None else 'unknown'} Hz reported" if mode else 'current mode unknown'
            scale=str(d['scale_percent'])+'%' if d['scale_percent'] is not None else 'unknown'
            lines.append(f"{d['label']} [{d['source']}] — {d['status']}; {m}; scale {scale}; {len(d['advertised_modes'])} advertised modes")
    lines.extend('NOTE: '+x for x in report['notes']);lines.append(report['privacy']);return '\n'.join(lines)


def run_report(operation:str,path:Path|None=None,cancel:threading.Event|None=None,timeout=18)->dict:
    if operation not in ('live','edid') or (operation=='edid' and path is None):raise ValueError('Invalid report request.')
    if cancel is not None and cancel.is_set():raise Cancelled('Cancelled')
    cmd=[sys.executable,str(Path(__file__).resolve()),'--_report-worker',operation]
    if path is not None:cmd.append(str(path.resolve()))
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
    try:proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=flags)
    except OSError as exc:raise ValueError('Could not launch local report worker.') from exc
    deadline=time.monotonic()+timeout
    try:
        while True:
            if cancel is not None and cancel.is_set():raise Cancelled('Cancelled')
            remaining=deadline-time.monotonic()
            if remaining<=0:raise ValueError('Read-only display report timed out.')
            try:out,_=proc.communicate(timeout=min(.12,remaining));break
            except subprocess.TimeoutExpired:pass
        if len(out)>8*1024*1024:raise ValueError('Display report exceeded the output limit.')
        try:report=json.loads(out.decode('utf-8'))
        except (UnicodeError,json.JSONDecodeError) as exc:raise ValueError('Invalid local report worker response.') from exc
        if proc.returncode or 'error' in report:raise ValueError(str(report.get('error','Report worker failed.')))
        return report
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0]=='--_report-worker':
        try:
            if len(argv)==2 and argv[1]=='live':report=live_report()
            elif len(argv)==3 and argv[1]=='edid':report=inspect_file(Path(argv[2]))
            else:raise ValueError('Invalid worker request.')
            print(json.dumps(report,ensure_ascii=True));return 0
        except (ValueError,OSError) as exc:print(json.dumps({'error':str(exc)},ensure_ascii=True));return 2
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=VERSION);sub=p.add_subparsers(dest='operation',required=True)
    a=sub.add_parser('live',help='Read current session/kernel display information');a.add_argument('--json',action='store_true')
    e=sub.add_parser('edid',help='Validate a user-selected EDID binary');e.add_argument('--file',required=True,type=Path);e.add_argument('--json',action='store_true')
    args=p.parse_args(argv)
    try:
        report=run_report(args.operation,args.file if args.operation=='edid' else None)
        print(json.dumps(report,ensure_ascii=True,indent=2) if args.json else report_text(report))
        return 0 if (report['valid'] if args.operation=='edid' else bool(report['session_displays'] or report['kernel_connectors'])) else 1
    except (ValueError,OSError) as exc:print('DisplayInfo: '+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130

if __name__=='__main__':raise SystemExit(main())

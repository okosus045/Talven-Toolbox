#!/usr/bin/env python3
"""Local JSON diagnostics, lossless number formatting, and offline schema checks."""
from __future__ import annotations

import argparse
from array import array
from bisect import bisect_right
import codecs
from dataclasses import dataclass
from decimal import Decimal,localcontext
import io
import json
from pathlib import Path
import os
import re
import stat
import subprocess
import sys
import threading
import time
import unicodedata

VERSION='0.1.0'
MAX_BYTES=8*1024*1024
MAX_DEPTH=128
MAX_NODES=100_000
MAX_NUMBER=256
MAX_FORMAT=32*1024*1024
MAX_ISSUES=500
WS=' \t\r\n'
NUMBER=re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')
SCHEMA_DIALECTS={'http://json-schema.org/draft-07/schema#':'Draft7Validator','http://json-schema.org/draft-07/schema':'Draft7Validator',
                 'https://json-schema.org/draft/2019-09/schema':'Draft201909Validator','https://json-schema.org/draft/2019-09/schema#':'Draft201909Validator',
                 'https://json-schema.org/draft/2020-12/schema':'Draft202012Validator','https://json-schema.org/draft/2020-12/schema#':'Draft202012Validator'}

class WorkbenchError(Exception):pass
class Cancelled(Exception):pass
class ParseProblem(Exception):
    def __init__(self,code,message,offset):self.code=code;self.message=message;self.offset=offset

@dataclass
class Member:
    key:str
    offset:int
    node:'Node'
@dataclass
class Node:
    kind:str
    value:object
    offset:int
@dataclass
class Document:
    root:Node|None
    report:dict
    line_starts:array
    source_signature:tuple|None=None
    def location(self,offset):
        line=bisect_right(self.line_starts,offset);return {'offset':offset,'line':line,'column':offset-self.line_starts[line-1]+1}


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():raise Cancelled('Operation cancelled')


def source_signature(path:Path):
    attrs=path.stat()
    if not stat.S_ISREG(attrs.st_mode) or attrs.st_size>MAX_BYTES:raise WorkbenchError('Select a regular JSON file up to 8 MiB.')
    return (attrs.st_dev,attrs.st_ino,attrs.st_size,attrs.st_mtime_ns,attrs.st_ctime_ns)


class Parser:
    def __init__(self,text,cancel=None):
        self.text=text;self.i=0;self.nodes=0;self.depth=0;self.duplicates=0;self.issues=[];self.cancel=cancel
        self.starts=array('I',[0]);self.starts.extend(m.end() for m in re.finditer(r'\r\n|\r|\n',text))
    def loc(self,index):
        line=bisect_right(self.starts,index);return {'offset':index,'line':line,'column':index-self.starts[line-1]+1}
    def fail(self,code,message,index=None):raise ParseProblem(code,message,self.i if index is None else index)
    def whitespace(self):
        while self.i<len(self.text) and self.text[self.i] in WS:self.i+=1
    def string(self):
        start=self.i
        try:value,end=json.decoder.scanstring(self.text,start+1,True)
        except json.JSONDecodeError as exc:self.fail('string-syntax','Invalid JSON string, escape, control character or missing closing quote.',exc.pos)
        except (ValueError,TypeError):self.fail('string-syntax','Invalid JSON string or escape.',start)
        self.i=end;return value,start
    def node(self,depth):
        check_cancel(self.cancel);self.whitespace();start=self.i
        if depth>MAX_DEPTH:self.fail('depth-limit','Document exceeds 128 nesting levels.')
        if self.nodes>=MAX_NODES:self.fail('node-limit','Document exceeds 100,000 value nodes.')
        self.nodes+=1;self.depth=max(self.depth,depth)
        if self.i>=len(self.text):self.fail('expected-value','Expected a JSON value, found end of file.')
        ch=self.text[self.i]
        if ch=='{':
            self.i+=1;self.whitespace();members=[];seen={}
            if self.i<len(self.text) and self.text[self.i]=='}':self.i+=1;return Node('object',members,start)
            while True:
                self.whitespace()
                if self.i>=len(self.text) or self.text[self.i]!='"':self.fail('expected-key','Expected a quoted object key.')
                key,keypos=self.string();self.whitespace()
                if self.i>=len(self.text) or self.text[self.i]!=':':self.fail('expected-colon','Expected a colon after the object key.')
                self.i+=1
                value=self.node(depth+1);members.append(Member(key,keypos,value))
                if key in seen:
                    self.duplicates+=1
                    if len(self.issues)<MAX_ISSUES:self.issues.append({'code':'duplicate-key','message':'Duplicate object key in the same object; key and values omitted.',**self.loc(keypos),'first_occurrence':self.loc(seen[key])})
                else:seen[key]=keypos
                self.whitespace()
                if self.i<len(self.text) and self.text[self.i]=='}':self.i+=1;break
                if self.i>=len(self.text) or self.text[self.i]!=',':self.fail('expected-comma-object','Expected a comma or closing object brace.')
                self.i+=1
            return Node('object',members,start)
        if ch=='[':
            self.i+=1;self.whitespace();items=[]
            if self.i<len(self.text) and self.text[self.i]==']':self.i+=1;return Node('array',items,start)
            while True:
                items.append(self.node(depth+1));self.whitespace()
                if self.i<len(self.text) and self.text[self.i]==']':self.i+=1;break
                if self.i>=len(self.text) or self.text[self.i]!=',':self.fail('expected-comma-array','Expected a comma or closing array bracket.')
                self.i+=1
            return Node('array',items,start)
        if ch=='"':
            value,_=self.string();return Node('string',value,start)
        for literal,kind,value in [('true','boolean',True),('false','boolean',False),('null','null',None)]:
            if self.text.startswith(literal,self.i):self.i+=len(literal);return Node(kind,value,start)
        if ch in '-0123456789':
            m=NUMBER.match(self.text,self.i)
            if m:
                raw=m.group();self.i=m.end()
                if len(raw)>MAX_NUMBER:self.fail('number-limit','Number token exceeds 256 characters.',start)
                return Node('number',raw,start)
        self.fail('expected-value','Expected a JSON value; nonstandard constants/comments are not accepted.')
    def run(self):
        root=None;complete=True;syntax_valid=True
        try:
            root=self.node(0);self.whitespace()
            if self.i!=len(self.text):self.fail('trailing-content','Unexpected content after the root JSON value.')
        except ParseProblem as problem:
            # Limit failures are indeterminate rather than proof of invalid JSON.
            if problem.code.endswith('-limit'):complete=False;syntax_valid=None
            else:syntax_valid=False
            self.issues.append({'code':problem.code,'message':problem.message,**self.loc(problem.offset)});root=None
        report={'version':VERSION,'complete':complete,'syntax_valid':syntax_valid,'valid':syntax_valid is True and self.duplicates==0,'duplicate_keys':self.duplicates,
                'node_count':self.nodes,'maximum_depth':self.depth,'root_kind':root.kind if root else None,'issues':self.issues,
                'duplicate_diagnostics_truncated':self.duplicates>sum(item['code']=='duplicate-key' for item in self.issues),
                'privacy':'No JSON property names, values, fragments or source paths in default diagnostics.'}
        return Document(root,report,self.starts)


def parse_text(text:str,cancel=None)->Document:
    if len(text)>MAX_BYTES:raise WorkbenchError('Text exceeds input limit.')
    return Parser(text,cancel).run()


def parse_file(path:Path,cancel=None)->Document:
    check_cancel(cancel);initial=source_signature(path)
    with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise WorkbenchError('Input exceeds 8 MiB.')
    encoding='utf-8'
    for mark,enc in ((codecs.BOM_UTF32_LE,'utf-32'),(codecs.BOM_UTF32_BE,'utf-32'),(codecs.BOM_UTF8,'utf-8-sig'),(codecs.BOM_UTF16_LE,'utf-16'),(codecs.BOM_UTF16_BE,'utf-16')):
        if raw.startswith(mark):encoding=enc;break
    try:text=raw.decode(encoding,errors='strict')
    except UnicodeError as exc:raise WorkbenchError('JSON must be UTF-8 or BOM-marked UTF-16/UTF-32; input decoding failed.') from exc
    doc=parse_text(text,cancel);doc.source_signature=initial;doc.report.update({'input_encoding':encoding,'input_bytes':len(raw)})
    if source_signature(path)!=initial:raise WorkbenchError('Source file changed during parsing; retry.')
    return doc


def node_children(node:Node):
    if node.kind=='object':return [(member.key,member.node,member.offset) for member in node.value]
    if node.kind=='array':return [(f'[{i}]',child,child.offset) for i,child in enumerate(node.value)]
    return []


def format_document(doc:Document,style='pretty',indent=2,cancel=None)->str:
    if not doc.report['valid'] or doc.root is None:raise WorkbenchError('Formatting requires valid complete JSON with no duplicate keys.')
    if style not in ('pretty','compact') or indent not in (2,4):raise WorkbenchError('Choose pretty/compact and indent 2 or 4.')
    pretty=style=='pretty';sink=io.StringIO();length=0
    def write(value):
        nonlocal length
        length+=len(value)
        if length>MAX_FORMAT:raise WorkbenchError('Formatted output exceeds 32 MiB.')
        sink.write(value)
    def newline(depth):
        if pretty:write('\n'+' '*(depth*indent))
    def render(node,depth):
        check_cancel(cancel)
        if node.kind=='object':
            write('{')
            for i,member in enumerate(node.value):
                if i:write(',')
                newline(depth+1);write(json.dumps(member.key,ensure_ascii=True));write(': ' if pretty else ':');render(member.node,depth+1)
            if node.value:newline(depth)
            write('}')
        elif node.kind=='array':
            write('[')
            for i,child in enumerate(node.value):
                if i:write(',')
                newline(depth+1);render(child,depth+1)
            if node.value:newline(depth)
            write(']')
        elif node.kind=='number':write(node.value) # Preserve exact raw number spelling, no float rounding.
        else:write(json.dumps(node.value,ensure_ascii=True,allow_nan=False))
    render(doc.root,0)
    if pretty:write('\n')
    return sink.getvalue()


def save_formatted(source:Path,dest:Path,content:str):
    if source.resolve()==dest.resolve() or dest.exists() or dest.is_symlink():raise WorkbenchError('Choose a new file, not the original or an existing path.')
    if len(content)>MAX_FORMAT:raise WorkbenchError('Formatted output exceeds 32 MiB.')
    identity=None
    try:
        with dest.open('x',encoding='utf-8',newline='') as f:
            attrs=os.fstat(f.fileno());identity=(attrs.st_dev,attrs.st_ino);f.write(content);f.flush();os.fsync(f.fileno())
    except OSError:
        if identity:
            try:
                attrs=dest.lstat()
                if attrs.st_ino and (attrs.st_dev,attrs.st_ino)==identity:dest.unlink()
            except OSError:pass
        raise


def python_value(node:Node):
    if node.kind=='object':return {member.key:python_value(member.node) for member in node.value}
    if node.kind=='array':return [python_value(child) for child in node.value]
    if node.kind=='number':
        # JSON numbers remain exact. Bound exponents before schema arithmetic.
        raw=node.value
        if '.' not in raw and 'e' not in raw.lower():return int(raw)
        value=Decimal(raw)
        if abs(value.adjusted())>1024 or abs(value.as_tuple().exponent)>1024:raise WorkbenchError('Number exponent exceeds the bounded schema arithmetic range.')
        if value==value.to_integral_value():return int(value)
        return value
    return node.value


def node_at(root:Node,path):
    current=root
    for part in path:
        if current.kind=='object' and isinstance(part,str):
            match=next((m.node for m in current.value if m.key==part),None)
            if match is None:break
            current=match
        elif current.kind=='array' and isinstance(part,int) and 0<=part<len(current.value):current=current.value[part]
        else:break
    return current


def schema_policy(node:Node,doc:Document)->list[dict]:
    issues=[]
    def walk(n):
        if n.kind=='object':
            for m in n.value:
                if m.key in ('$ref','$dynamicRef','$recursiveRef') and (m.node.kind!='string' or not m.node.value.startswith('#')):
                    if len(issues)<100:issues.append({'code':'external-ref-blocked','message':'Only local fragment references beginning # are allowed.',**doc.location(m.offset)})
                if m.key=='$schema' and (m.node.kind!='string' or m.node.value not in SCHEMA_DIALECTS):
                    if len(issues)<100:issues.append({'code':'unsupported-dialect','message':'Only bundled supported schema dialects are allowed.',**doc.location(m.offset)})
                walk(m.node)
        elif n.kind=='array':
            for x in n.value:walk(x)
    walk(node);return issues


def schema_check(instance:Document,schema:Document)->dict:
    result={'status':'unavailable','valid':None,'issues':[],'truncated':False,'privacy':'Schema error values and property path names omitted.'}
    if not instance.report['valid'] or instance.root is None:
        result['status']='instance-invalid';result['issues']=[{'code':'invalid-instance','message':'Instance must have complete valid JSON without duplicate keys.'}];return result
    if not schema.report['valid'] or schema.root is None:
        result['status']='schema-invalid';result['issues']=schema.report['issues'];return result
    policy=schema_policy(schema.root,schema)
    if policy:result['status']='policy-blocked';result['issues']=policy;result['truncated']=len(policy)>=100;return result
    try:
        import jsonschema
        from referencing import Registry
        from referencing.exceptions import NoSuchResource
    except (ImportError,OSError):
        result['issues']=[{'code':'dependency-unavailable','message':'Install jsonschema >=4.18 and referencing for optional schema checks.'}];return result
    def deny(uri):raise NoSuchResource(ref=uri)
    try:
        with localcontext() as ctx:
            ctx.prec=4096
            data=python_value(instance.root);definition=python_value(schema.root)
            dialect=definition.get('$schema') if isinstance(definition,dict) else None
            name=SCHEMA_DIALECTS.get(dialect,'Draft202012Validator')
            cls=getattr(jsonschema,name)
            try:cls.check_schema(definition)
            except jsonschema.exceptions.SchemaError as error:
                location=schema.location(node_at(schema.root,error.absolute_path).offset)
                result['status']='schema-invalid';result['issues']=[{'code':'invalid-schema','message':'Schema does not conform to bundled meta-schema.',**location}];return result
            # Explicit registry blocks all retrieval, even if a nested reference escapes preflight policy.
            validator=cls(definition,registry=Registry(retrieve=deny))
            for i,error in enumerate(validator.iter_errors(data)):
                if i>=100:result['truncated']=True;break
                key=error.validator if isinstance(error.validator,str) and re.fullmatch(r'[A-Za-z$][A-Za-z0-9_$-]{0,80}',error.validator) else 'schema-rule'
                result['issues'].append({'code':'schema-violation','keyword':key,'message':'Instance violates schema rule; values omitted.',**instance.location(node_at(instance.root,error.absolute_path).offset)})
            result['valid']=not result['issues'];result['status']='valid' if result['valid'] else 'violations';return result
    except Exception:
        # Never surface library exception strings, which may contain personal data/path or reference values.
        result['status']='validation-unavailable';result['issues']=[{'code':'schema-engine-error','message':'Local schema engine could not complete validation; check local references, supported dialect/dependencies and numeric limits.'}];return result


def run_schema(instance_path:Path,schema_path:Path,cancel:threading.Event|None=None,timeout=12)->dict:
    check_cancel(cancel);source_signature(instance_path);source_signature(schema_path)
    cmd=[sys.executable,str(Path(__file__).resolve()),'--_schema-worker',str(instance_path.resolve()),str(schema_path.resolve())]
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=flags);deadline=time.monotonic()+timeout
    try:
        while True:
            check_cancel(cancel);remaining=deadline-time.monotonic()
            if remaining<=0:raise WorkbenchError('Schema validation timed out; no validity conclusion.')
            try:out,_=proc.communicate(timeout=min(.12,remaining));break
            except subprocess.TimeoutExpired:pass
        if len(out)>1024*1024:raise WorkbenchError('Schema report exceeds output limit.')
        try:report=json.loads(out.decode('utf-8'))
        except (UnicodeError,json.JSONDecodeError) as exc:raise WorkbenchError('Invalid local schema-worker response.') from exc
        if proc.returncode or 'error' in report:raise WorkbenchError(str(report.get('error','Local schema worker failed.')))
        return report
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()


def printable(value:str)->str:return ''.join(ch if not unicodedata.category(ch).startswith('C') else f'\\u{ord(ch):04x}' for ch in value)


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0]=='--_schema-worker':
        try:
            if len(argv)!=3:raise WorkbenchError('Invalid worker call.')
            a=parse_file(Path(argv[1]));b=parse_file(Path(argv[2]))
            # Defense in depth in our disposable worker: deny standard Python URL/socket connects.
            # The schema policy and no-retrieval Registry remain the primary barriers.
            from unittest.mock import patch
            def deny_network(*args,**kwargs):raise OSError('Network access disabled for schema validation.')
            with patch('urllib.request.urlopen',side_effect=deny_network), patch('socket.create_connection',side_effect=deny_network), patch('socket.socket.connect',side_effect=deny_network), patch('socket.socket.connect_ex',side_effect=deny_network):
                result=schema_check(a,b)
            print(json.dumps(result,ensure_ascii=True));return 0
        except (WorkbenchError,OSError,ValueError) as exc:print(json.dumps({'error':str(exc)},ensure_ascii=True));return 2
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=VERSION);sub=p.add_subparsers(dest='operation',required=True)
    a=sub.add_parser('check');a.add_argument('--file',required=True,type=Path);a.add_argument('--schema',type=Path);a.add_argument('--json',action='store_true')
    b=sub.add_parser('format');b.add_argument('--file',required=True,type=Path);b.add_argument('--style',choices=['pretty','compact'],default='pretty');b.add_argument('--indent',choices=[2,4],type=int,default=2);b.add_argument('--output',type=Path,help='Explicitly create a new file; formatted output contains private values')
    args=p.parse_args(argv)
    try:
        doc=parse_file(args.file)
        if args.operation=='format':
            content=format_document(doc,args.style,args.indent)
            if args.output:save_formatted(args.file,args.output,content);print('New formatted file created; original unchanged.')
            else:print('Warning: explicitly requested formatted JSON includes source values.',file=sys.stderr);sys.stdout.write(content)
            return 0
        report=dict(doc.report)
        if args.schema:
            report['schema']=run_schema(args.file,args.schema)
            if source_signature(args.file)!=doc.source_signature:raise WorkbenchError('Instance file changed during schema check; retry.')
        if args.json:print(json.dumps(report,ensure_ascii=True,indent=2))
        else:
            print(f"Syntax: {report['syntax_valid']} · duplicates: {report['duplicate_keys']} · nodes: {report['node_count']}")
            for issue in report['issues']:print(f"{issue['code']} at {issue['line']}:{issue['column']}: {issue['message']}")
            if 'schema' in report:
                print('Schema: '+report['schema']['status'])
                for issue in report['schema']['issues']:print(f"{issue['code']} {issue.get('line','?')}:{issue.get('column','?')}: {issue['message']}")
        return 0 if report['valid'] and ('schema' not in report or report['schema']['valid'] is True) else 1
    except (WorkbenchError,OSError,ValueError) as exc:print('JsonWorkbench: '+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130

if __name__=='__main__':raise SystemExit(main())

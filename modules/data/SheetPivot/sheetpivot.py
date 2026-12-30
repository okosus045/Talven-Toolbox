"""Local categorical aggregation with bounded Decimal arithmetic."""
from __future__ import annotations
import argparse,csv,json,re,sys
from decimal import Decimal,localcontext,InvalidOperation
from pathlib import Path
from dataclasses import dataclass
from tableinput import load,TableError,DELIMITERS,ENCODINGS
MAX_GROUPS=10000
MAX_PREVIEW=100
NUMBER=re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?',re.ASCII)
class PivotError(ValueError):pass
@dataclass
class Group:
    rows:int=0
    valid:int=0
    missing:int=0
    invalid:int=0
    total:Decimal=Decimal(0)
    min:Decimal|None=None
    max:Decimal|None=None

def parse_number(value):
    text=value.strip()
    if not text:return 'missing',None
    if len(text)>100 or not NUMBER.fullmatch(text):return 'invalid',None
    try:
        n=Decimal(text)
        if not n.is_finite() or not -100<=n.as_tuple().exponent<=100 or not -100<=n.adjusted()<=100:return 'invalid',None
        return 'valid',n
    except (InvalidOperation,ValueError):return 'invalid',None

def decimal_text(value):
    return '' if value is None else format(value,'f')

def aggregate(table,groups,numeric=None):
    if not groups or len(set(groups))!=len(groups) or any(x not in table.headers for x in groups):raise PivotError('Choose distinct existing group columns.')
    if numeric is not None and (numeric not in table.headers or numeric in groups):raise PivotError('Numeric column must be an existing non-group column.')
    indexes=[table.headers.index(x) for x in groups];number_index=table.headers.index(numeric) if numeric is not None else None
    results={};count_missing=count_invalid=count_valid=blank_groups=0
    # Max operand order/exponent ±100, max 100k rows; 512 digits comfortably preserves exact sums.
    with localcontext() as ctx:
        ctx.prec=512
        for row in table.rows:
            key=tuple(row[i] for i in indexes)
            if any(not v.strip() for v in key):blank_groups+=1
            if key not in results:
                if len(results)>=MAX_GROUPS:raise PivotError('Group limit exceeded (10,000). Narrow the group columns.')
                results[key]=Group()
            group=results[key];group.rows+=1
            if number_index is None:continue
            state,n=parse_number(row[number_index])
            if state=='missing':group.missing+=1;count_missing+=1;continue
            if state=='invalid':group.invalid+=1;count_invalid+=1;continue
            count_valid+=1;group.valid+=1;group.total+=n
            group.min=n if group.min is None else min(group.min,n)
            group.max=n if group.max is None else max(group.max,n)
    report={'rows':len(table.rows),'groups':len(results),'group_columns':len(groups),'numeric_selected':numeric is not None,'valid_numeric_rows':count_valid,'missing_numeric_rows':count_missing,'invalid_numeric_rows':count_invalid,'rows_with_blank_group':blank_groups,'separator':table.delimiter}
    return report,results

def group_record(key,g,numeric):
    record={'labels':key,'count':g.rows}
    if not numeric:return record
    # Mean is exactly total/valid; decimal display is rounded to 28 significant digits if needed.
    mean=None
    if g.valid:
        with localcontext() as ctx:ctx.prec=28;mean=g.total/Decimal(g.valid)
    record.update(valid_numeric=g.valid,missing_numeric=g.missing,invalid_numeric=g.invalid,
                  sum=decimal_text(g.total) if g.valid else '',min=decimal_text(g.min),max=decimal_text(g.max),
                  mean_decimal=decimal_text(mean),mean_exact_numerator=decimal_text(g.total) if g.valid else '',mean_exact_denominator=g.valid if g.valid else '')
    return record

def escape(value):
    # Prefix spreadsheet formula-like labels and headers, including leading space/control.
    text=str(value)
    return "'"+text if text.startswith(('\t','\r','\n')) or text.lstrip().startswith(('=','+','-','@')) else text

def export(path,groups,results,numeric):
    # Generated numeric metrics use validated decimal format and cannot contain formulas.
    metrics=['count']+(['valid_numeric','missing_numeric','invalid_numeric','sum','min','max','mean_decimal','mean_exact_numerator','mean_exact_denominator'] if numeric else [])
    names=[f'group_{i+1}: {name}' for i,name in enumerate(groups)]
    with Path(path).open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream);writer.writerow([escape(n) for n in names]+metrics)
        for key,g in results.items():
            r=group_record(key,g,numeric);writer.writerow([escape(x) for x in key]+[r[m] for m in metrics])

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('table',type=Path);p.add_argument('--group',action='append',required=True)
    p.add_argument('--numeric');p.add_argument('--separator',choices=('auto',*DELIMITERS),default='auto');p.add_argument('--encoding',choices=ENCODINGS,default='auto')
    p.add_argument('--preview',action='store_true');p.add_argument('--export',type=Path);p.add_argument('--report',type=Path)
    a=p.parse_args(argv)
    try:
        t=load(a.table,a.separator,a.encoding);report,results=aggregate(t,a.group,a.numeric)
        if a.export:export(a.export,a.group,results,a.numeric is not None)
        if a.report:
            with a.report.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
        output={'report':report,'local_preview':[group_record(k,v,a.numeric is not None) for k,v in list(results.items())[:MAX_PREVIEW]]} if a.preview else report
        print(json.dumps(output,indent=2,ensure_ascii=True));return 0
    except (PivotError,TableError,OSError) as e:
        print(str(e) if isinstance(e,(PivotError,TableError)) else 'Cannot read or create new output.',file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())

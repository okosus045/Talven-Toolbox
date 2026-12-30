import json,re,stat,html
from pathlib import Path
MAX_BYTES=4*1024*1024
MAX_ITEMS=10000
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z")

def unique_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError("Duplicate JSON key")
        d[k]=v
    return d

def validate(data):
    if not isinstance(data,dict) or set(data)!={"schema","boxes","items"} or type(data["schema"]) is not int or data["schema"]!=1: raise ValueError("Unsupported inventory schema")
    boxes=data["boxes"]; items=data["items"]
    if not isinstance(boxes,list) or not isinstance(items,list) or len(boxes)>1000 or len(items)>MAX_ITEMS: raise ValueError("Invalid collection or size limit exceeded")
    seen=set()
    for b in boxes:
        if not isinstance(b,str) or not ID.fullmatch(b) or b.casefold() in seen: raise ValueError("Invalid or duplicate box identifier")
        seen.add(b.casefold())
    boxset=set(boxes); seen=set()
    for r in items:
        if not isinstance(r,dict) or set(r)!={"id","name","qty","category","box"}: raise ValueError("Invalid item fields")
        if not isinstance(r["id"],str) or not ID.fullmatch(r["id"]) or r["id"].casefold() in seen: raise ValueError("Invalid or duplicate item identifier")
        seen.add(r["id"].casefold())
        if not isinstance(r["box"],str) or r["box"] not in boxset: raise ValueError("Unknown box")
        if type(r["qty"]) is not int or not 1<=r["qty"]<=1000000: raise ValueError("Quantity must be 1–1000000")
        for field in ("name","category"):
            v=r[field]
            if not isinstance(v,str) or len(v)>120 or any(not c.isprintable() for c in v) or (field=="name" and not v.strip()): raise ValueError("Invalid name or category")
    return data

def empty():return {"schema":1,"boxes":[],"items":[]}

def read(path):
    path=Path(path)
    if not stat.S_ISREG(path.stat().st_mode): raise ValueError("Select an ordinary file")
    with path.open("rb") as f: content=f.read(MAX_BYTES+1)
    if len(content)>MAX_BYTES: raise ValueError("Inventory exceeds 4 MiB")
    try:return validate(json.loads(content.decode("utf-8"),object_pairs_hook=unique_pairs))
    except (UnicodeError, RecursionError, TypeError) as exc:raise ValueError("Invalid inventory encoding or structure") from exc

def new_write(path, data):
    with Path(path).open("xb") as f:
        if f.write(data)!=len(data):raise OSError("Incomplete write")

def save(path,data):
    value=json.dumps(validate(data),ensure_ascii=False,indent=2).encode("utf-8")+b"\n"
    if len(value)>MAX_BYTES:raise ValueError("Inventory exceeds 4 MiB")
    new_write(path,value)

def updated(data, *, box=None, item=None):
    v={"schema":1,"boxes":list(data["boxes"]),"items":list(data["items"])}
    if box is not None:v["boxes"].append(box)
    if item is not None:
        for i,r in enumerate(v["items"]):
            if r["id"]==item["id"]:
                v["items"][i]=dict(item);break
        else:v["items"].append(dict(item))
    return validate(v)

def search(data,q):
    needle=q.casefold()
    return [dict(r) for r in data["items"] if any(needle in str(r[k]).casefold() for k in ("id","name","category","box"))]

def labels(path,data):
    boxes=validate(data)["boxes"]
    # One column of fixed-size labels. Only validated ASCII identifiers, nothing else.
    height=max(1,len(boxes))*36
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="{height}mm" viewBox="0 0 100 {height}">']
    for i,b in enumerate(boxes):
        y=i*36
        svg.append(f'<rect x="1" y="{y+1}" width="98" height="34" fill="white" stroke="black" stroke-width=".4"/><text x="50" y="{y+20}" text-anchor="middle" font-family="sans-serif" font-size="4.3">{html.escape(b)}</text>')
    svg.append("</svg>")
    new_write(path,("\n".join(svg)+"\n").encode("utf-8"))

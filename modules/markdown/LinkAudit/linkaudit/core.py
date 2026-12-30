"""Bounded local Markdown/HTML link checks. No external URL requests."""
from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import html
import json
import os
from pathlib import Path,PurePosixPath
import re
import stat
import unicodedata
from urllib.parse import unquote,urlsplit

DOC_SUFFIX={".md",".markdown",".html",".htm"}
SKIP_DIRS={".git","node_modules",".venv","__pycache__"}
MAX_DOC_BYTES=2*1024*1024


class Cancelled(Exception):pass


@dataclass(frozen=True)
class Link:
    line:int
    target:str


@dataclass
class Document:
    kind:str
    anchors:set[str]
    links:list[Link]
    base_present:bool=False


def mask_inline(line):
    # Approximate single-line Markdown code spans with matching backtick runs.
    return re.sub(r"(?<!\\)(`+) .*? \1(?!`)",lambda m:" "*len(m.group()),line,flags=re.X)


def clean_md(text):
    """Mask fenced and inline code, preserve line offsets for reports."""
    output=[];delimiter=None
    for line in text.splitlines():
        match=re.match(r"^ {0,3}(`{3,}|~{3,})",line)
        if delimiter:
            output.append("")
            if match and match.group(1)[0]==delimiter[0] and len(match.group(1))>=len(delimiter) and not line[len(match.group()):].strip():
                delimiter=None
        elif match:
            delimiter=match.group(1);output.append("")
        elif line.startswith(("    ","\t")):
            output.append("")
        else:output.append(mask_inline(line))
    return output


class HtmlLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.anchors=set();self.hidden_depth=0;self.base_present=False
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        if tag in ("script","style"):
            # External resource attributes are still links; no JS/CSS execution.
            self.hidden_depth+=1
        if tag=="base" and values.get("href") is not None:
            self.base_present=True
        for key in ("href","src"):
            val=values.get(key)
            if val is not None:self.links.append(Link(self.getpos()[0],val))
        val=values.get("id")
        if val:self.anchors.add(val)
        if tag=="a" and values.get("name"):self.anchors.add(values["name"])
    def handle_startendtag(self,tag,attrs):self.handle_starttag(tag,attrs)


def parse_html(text):
    p=HtmlLinks();p.feed(text);p.close()
    return Document("html",p.anchors,p.links,p.base_present)


def slug(value):
    # Approximate common Markdown renderer slug rules, intentionally advisory.
    value=re.sub(r"!?(\[([^\]]+)\])\([^)]*\)",r"\2",value)
    value=re.sub(r"<[^>]*>","",value)
    value=html.unescape(value).strip().lower()
    return "".join("-" if c.isspace() else c for c in value if c in "-_" or c.isspace() or unicodedata.category(c)[0] in "LNM")


def dest_token(raw):
    raw=raw.lstrip()
    if raw.startswith("<"):
        m=re.match(r"<([^>]+)>",raw)
        return m.group(1) if m else None
    depth=0;escape=False;chars=[]
    for c in raw:
        if escape:
            chars.append(c);escape=False;continue
        if c=="\\":escape=True;continue
        if c=="(" :depth+=1
        if c==")" and depth:depth-=1
        if c.isspace() and depth==0:break
        chars.append(c)
    return "".join(chars) or None


def inline_links(line):
    # Single-line inline links including balanced destination parentheses.
    start=re.compile(r"(?<!\\)!?\[[^\]\n]*(?<!\\)\]\(")
    results=[]
    for m in start.finditer(line):
        tail=line[m.end():];depth=1;escape=False;angle=False;end=None
        for i,c in enumerate(tail):
            if escape:escape=False;continue
            if c=="\\":escape=True;continue
            if i==0 and c=="<":angle=True;continue
            if angle:
                if c==">":angle=False
                continue
            if c=="(":depth+=1
            if c==")":
                depth-=1
                if depth==0:end=i;break
        if end is not None:
            dest=dest_token(tail[:end])
            if dest is not None:results.append((m.start(),m.end()+end+1,dest))
    return results


def parse_markdown(text):
    if any(len(line)>16_384 for line in text.splitlines()):
        raise ValueError("Markdown line exceeds 16384 characters")
    lines=clean_md(text);anchors=set();links=[];refs={};seen=set();definitions=set();next_suffix={}
    # Inline HTML anchors and href/src are recognized without rendering.
    h=parse_html("\n".join(lines));anchors.update(h.anchors);links.extend(h.links)
    def add_heading(value):
        base=slug(value)
        if not base:return
        candidate=base
        if candidate in seen:
            n=next_suffix.get(base,1)
            while f"{base}-{n}" in seen:n+=1
            candidate=f"{base}-{n}";next_suffix[base]=n+1
        seen.add(candidate);anchors.add(candidate)
    for i,line in enumerate(lines,1):
        m=re.match(r"^ {0,3}#{1,6}[ \t]+(.+?)\s*#*\s*$",line)
        if m:add_heading(m.group(1))
        elif i>1 and re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*",line) and lines[i-2].strip() and not lines[i-2].lstrip().startswith("#"):
            add_heading(lines[i-2])
        m=re.match(r"^ {0,3}\[([^\]]+)\]:\s*(.+)$",line)
        if m:
            label=" ".join(m.group(1).split()).casefold()
            dest=dest_token(m.group(2))
            if dest is not None:
                # Audit definition once even if never used; repeated references
                # need not cause duplicate target checks.
                refs.setdefault(label,dest);links.append(Link(i,dest));definitions.add(i)
    for i,line in enumerate(lines,1):
        if i in definitions:continue
        for _,_,target in inline_links(line):links.append(Link(i,target))
        for autolink in re.finditer(r"<((?:https?://|mailto:)[^<>\s]+)>",line,re.I):
            links.append(Link(i,autolink.group(1)))
        # Explicit missing reference definitions are reported, without reference text.
        for m in re.finditer(r"(?<!\\)!?\[([^\]]+)\]\[([^\]]*)\]",line):
            label=" ".join((m.group(2) or m.group(1)).split()).casefold()
            if label not in refs:links.append(Link(i,"\x00missing-reference"))
    return Document("markdown",anchors,links,h.base_present)


def reparse(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,"st_file_attributes",0)&0x400)


def validate_parts(parts):
    for part in parts:
        if part in ("",".","..") or "/" in part or "\\" in part or "\x00" in part:
            raise ValueError("unsafe path component")


def open_directory(root,parts):
    validate_parts(parts)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in parts:
            nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=nxt
        return fd
    except BaseException:
        os.close(fd);raise


def fd_supported():
    return os.name!="nt" and os.open in os.supports_dir_fd and hasattr(os,"O_NOFOLLOW")


def safe_stat(root,parts):
    """Lexical components only. Never resolve a candidate through a symlink."""
    validate_parts(parts)
    if fd_supported():
        if not parts:return root.lstat()
        fd=open_directory(root,parts[:-1])
        try:st=os.stat(parts[-1],dir_fd=fd,follow_symlinks=False)
        finally:os.close(fd)
        if reparse(st):raise PermissionError("symbolic link or reparse point")
        return st
    path=root
    for part in parts:
        path=path/part;st=path.lstat()
        if reparse(st):raise PermissionError("symbolic link or reparse point")
    return path.lstat()


def relative_target(source,target,site_root=False):
    """Classify URL, return local root-relative tuple/fragment or safe status."""
    if target=="\x00missing-reference":return "missing_reference",None,None
    target=html.unescape(target).strip()
    if any(ord(c)<32 or ord(c)==127 for c in target):
        return "invalid_target",None,None
    if re.match(r"^[A-Za-z]:[\\/]",target) or target.startswith("\\"):
        return "escaping_path",None,None
    try:u=urlsplit(target)
    except ValueError:return "invalid_target",None,None
    if u.scheme or u.netloc:return "external_unchecked",None,None
    try:
        # A decoded slash or \ can change lexical traversal, so normalize then check.
        path=unquote(u.path,errors="strict")
        frag=unquote(u.fragment,errors="strict")
    except UnicodeError:return "invalid_target",None,None
    if any(ord(c)<32 or ord(c)==127 for c in path+frag) or "\\" in path:
        return "invalid_target",None,None
    if path.startswith("/") and not site_root:return "absolute_unchecked",None,None
    if path.startswith("/"):
        parts=[]
    elif not path:
        return "local",tuple(PurePosixPath(source).parts),frag
    else:parts=list(PurePosixPath(source).parent.parts)
    for item in path.split("/"):
        if item in ("","."):continue
        if item=="..":
            if not parts:return "escaping_path",None,None
            parts.pop()
        else:
            if re.match(r"^[A-Za-z]:",item):return "escaping_path",None,None
            parts.append(item)
    return "local",tuple(parts),frag


def read_doc(root,parts):
    before=safe_stat(root,parts)
    if not stat.S_ISREG(before.st_mode):raise ValueError("not a regular document")
    if before.st_size>MAX_DOC_BYTES:raise ValueError("document exceeds 2 MiB")
    path=root.joinpath(*parts)
    # POSIX descriptor-relative traversal prevents parent symlink replacement
    # during opening. Windows has no equivalent stdlib dir_fd traversal; lstat
    # prechecks and post-open identity checks guard ordinary local scans.
    if fd_supported():
        directory=open_directory(root,parts[:-1])
        try:fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|getattr(os,"O_NONBLOCK",0),dir_fd=directory)
        finally:os.close(directory)
    else:
        fd=os.open(path,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,"rb") as f:
        opened=os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev,before.st_ino)!=(opened.st_dev,opened.st_ino):
            raise OSError("document changed during scan")
        data=f.read(MAX_DOC_BYTES+1)
    if len(data)>MAX_DOC_BYTES:raise ValueError("document exceeds 2 MiB")
    text=data.decode("utf-8-sig")
    suffix=Path(parts[-1]).suffix.lower()
    return parse_markdown(text) if suffix in (".md",".markdown") else parse_html(text)


STATUS_LEVEL={"ok":"ok","external_unchecked":"unchecked","absolute_unchecked":"unchecked","directory_anchor_unchecked":"unchecked",
              "anchor_format_unchecked":"unchecked","anchor_unchecked":"unchecked","missing_anchor":"error","anchor_unresolved":"warning",
              "missing_target":"error","escaping_path":"error","invalid_target":"error","link_unchecked":"unchecked",
              "missing_reference":"warning","base_unchecked":"unchecked","read_error":"warning","scan_limit":"warning"}


from contextlib import contextmanager

@contextmanager
def directory_entries(root,parts):
    if fd_supported():
        fd=open_directory(root,parts)
        try:
            with os.scandir(fd) as entries:yield entries
        finally:os.close(fd)
    else:
        with os.scandir(root.joinpath(*parts)) as entries:yield entries


def audit(root,*,site_root=False,cancel=lambda:False,max_entries=50_000,max_docs=5000,max_links=100_000,max_total_bytes=64*1024*1024):
    if min(max_entries,max_docs,max_links,max_total_bytes)<1:raise ValueError("invalid limits")
    root=Path(root).absolute()
    st=root.lstat()
    if reparse(st) or not stat.S_ISDIR(st.st_mode):raise ValueError("select a real directory, not a symlink/junction")
    root=root.resolve(strict=True)
    records=[];docs={};failed=set();entries=0;skips=0;scan_errors=0;limited=False;scanned_bytes=0;cached_links=0
    def stopped():
        if cancel():raise Cancelled("scan cancelled")
    def record(source,line,status,target=None):
        records.append({"source":source,"line":line,"status":status,"level":STATUS_LEVEL[status],"target":target})
    stack=[()]
    while stack:
        stopped();prefix=stack.pop()
        try:
            ds=safe_stat(root,prefix)
            if reparse(ds) or not stat.S_ISDIR(ds.st_mode):skips+=1;continue
            with directory_entries(root,prefix) as directory:
                for entry in directory:
                    stopped();entries+=1
                    if entries>max_entries or len(docs)+len(failed)>=max_docs:
                        limited=True;break
                    part=prefix+(entry.name,);rel="/".join(part)
                    try:s=entry.stat(follow_symlinks=False)
                    except OSError:scan_errors+=1;record(rel,0,"read_error");continue
                    if reparse(s):skips+=1;continue
                    if stat.S_ISDIR(s.st_mode):
                        if entry.name not in SKIP_DIRS:stack.append(part)
                        else:skips+=1
                    elif stat.S_ISREG(s.st_mode) and Path(entry.name).suffix.lower() in DOC_SUFFIX:
                        if s.st_size>MAX_DOC_BYTES:
                            failed.add(part);scan_errors+=1;record(rel,0,"read_error");continue
                        if scanned_bytes+s.st_size>max_total_bytes:
                            limited=True;break
                        scanned_bytes+=s.st_size
                        try:
                            parsed=read_doc(root,part)
                            if cached_links+len(parsed.links)>max_links:
                                limited=True;break
                            docs[part]=parsed;cached_links+=len(parsed.links)
                        except (OSError,ValueError,UnicodeError):failed.add(part);scan_errors+=1;record(rel,0,"read_error")
            if limited:break
        except (OSError,ValueError):
            scan_errors+=1;record("/".join(prefix) or ".",0,"read_error")
    # Prohibit reads outside root. Destination existence is checked lexically.
    # Cache only parsed selected-root documents; anchors in skipped docs are unchecked.
    count=0
    for source,doc in docs.items():
        rel="/".join(source)
        for link in doc.links:
            stopped();count+=1
            if count>max_links:limited=True;break
            status,local,frag=relative_target(rel,link.target,site_root)
            if status!="local":
                record(rel,link.line,status);continue
            if doc.base_present:
                record(rel,link.line,"base_unchecked");continue
            # Keep only resolved *relative* path/fragment, never query parameters.
            dest="/".join(local) or "."
            target=dest+("#"+frag if frag else "")
            try:s=safe_stat(root,local)
            except FileNotFoundError:record(rel,link.line,"missing_target",target);continue
            except PermissionError:record(rel,link.line,"link_unchecked",target);continue
            except (OSError,ValueError):record(rel,link.line,"link_unchecked",target);continue
            if frag:
                if stat.S_ISDIR(s.st_mode):record(rel,link.line,"directory_anchor_unchecked",target);continue
                suffix=Path(local[-1]).suffix.lower() if local else ""
                if suffix not in DOC_SUFFIX:record(rel,link.line,"anchor_format_unchecked",target);continue
                linked=docs.get(local)
                if linked is None:record(rel,link.line,"anchor_unchecked",target);continue
                if frag not in linked.anchors:
                    record(rel,link.line,"missing_anchor" if linked.kind=="html" else "anchor_unresolved",target);continue
            record(rel,link.line,"ok",target)
        if count>max_links:break
    if limited:record(".",0,"scan_limit")
    counts={}
    for r in records:counts[r["status"]]=counts.get(r["status"],0)+1
    return {"schema":1,"kind":"link_audit","documents":len(docs),"scanned_bytes":scanned_bytes,"skipped_entries":skips,
            "scan_errors":scan_errors,"bounded":limited,"links_checked":min(count,max_links),"site_root_links":site_root,
            "counts":counts,"records":records,
            "notes":["HTTP/HTTPS/other schemes are unchecked; no DNS or network requests.",
                     "Absolute slash paths unchecked by default; optional site-root mode interprets them inside selected root.",
                     "Symlinks/junctions skipped; target outside root never resolved. POSIX document opens use directory descriptors; scan a trusted non-mutating root on Windows.",
                     "Markdown parsing/heading slugs are approximate and warnings are advisory. No full renderer, multi-line links, CSS URL/srcset, script-generated links or dynamic anchors.",
                     "HTML id/name exact in static source; no script execution. Relative URL queries omitted from report.",
                     "Directories exist-check only; no web server routing or index resolution. HTML base URLs are unchecked.",
                     "Unscanned targets/anchors and permission failures remain unchecked."]}


def redacted(report):
    result={k:v for k,v in report.items() if k!="records"}
    names={}
    rows=[]
    for r in report["records"]:
        key=r["source"]
        if key not in names:names[key]="D"+str(len(names)+1)
        rows.append({"document":names[key],"line":r["line"],"status":r["status"],"level":r["level"]})
    result["kind"]="link_audit_redacted";result["records"]=rows
    return result


def write_report(report,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write("\n")


def describe(report):
    lines=[f'{report["documents"]} documents • {report["links_checked"]} link observations • bounded={report["bounded"]}',
           f'Counts: {report["counts"]}']
    for rec in [x for x in report["records"] if x["level"]!="ok"][:60]:
        lines.append(f'{rec.get("source",rec.get("document"))}:{rec["line"]} {rec["status"]}'+(f' → {rec["target"]}' if rec.get("target") else ""))
    lines.append("External links are unchecked; no network activity.")
    return "\n".join(lines)

"""Bounded local XML inspection; no DTDs or resolving external resources."""
from dataclasses import dataclass,field
from pathlib import Path
from xml.parsers import expat
from xml.dom import minidom
import os

MAX_BYTES=1024*1024
MAX_DEPTH=64
MAX_NODES=10000
MAX_ATTRS=128
XML="http://www.w3.org/XML/1998/namespace"
XSI="http://www.w3.org/2001/XMLSchema-instance"
XI="http://www.w3.org/2001/XInclude"

class PolicyError(ValueError): pass
@dataclass
class Node:
    number:int
    parent:int|None
    line:int
    name:str
    attribute_count:int

@dataclass
class Inspection:
    nodes:list[Node]=field(default_factory=list)
    report:dict=field(default_factory=dict)

def read_document(path):
    p=Path(path)
    if os.name=="nt" and str(p).startswith(("\\\\","//")):
        raise ValueError("Remote paths are unsupported")
    try:
        if p.is_symlink() or not p.is_file(): raise ValueError("Choose a regular local XML file")
        with p.open("rb") as f: content=f.read(MAX_BYTES+1)
    except OSError: raise ValueError("Unable to read selected file") from None
    if len(content)>MAX_BYTES: raise ValueError("XML exceeds 1 MiB")
    return content

def inspect(data:bytes)->Inspection:
    if len(data)>MAX_BYTES: raise ValueError("XML exceeds 1 MiB")
    try: data.decode("utf-8-sig")
    except UnicodeError: raise ValueError("Use UTF-8 XML") from None
    parser=expat.ParserCreate("UTF-8","}")
    result=Inspection(); stack=[]; ids={}; deepest=0; attrs_total=0
    def fail(reason):
        raise PolicyError(f"{reason} (line {parser.CurrentLineNumber})")
    def prohibited(*_): fail("DOCTYPE, declared entities and external references are prohibited")
    parser.StartDoctypeDeclHandler=prohibited
    parser.EntityDeclHandler=prohibited
    parser.UnparsedEntityDeclHandler=prohibited
    parser.ExternalEntityRefHandler=prohibited
    parser.SkippedEntityHandler=prohibited
    parser.NotationDeclHandler=prohibited
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    def declaration(version,encoding,standalone):
        if encoding and encoding.lower().replace("-","")!="utf8": fail("Only UTF-8 XML is supported")
    parser.XmlDeclHandler=declaration
    def processing(*_): fail("Processing instructions are prohibited")
    parser.ProcessingInstructionHandler=processing
    def start(name,attrs):
        nonlocal deepest,attrs_total
        if len(stack)>=MAX_DEPTH: fail("XML nesting exceeds 64 levels")
        if len(result.nodes)>=MAX_NODES: fail("XML exceeds 10000 elements")
        if len(attrs)>MAX_ATTRS: fail("Element exceeds 128 attributes")
        if name.startswith(XI+"}"): fail("XInclude is prohibited")
        for key,value in attrs.items():
            local=key.rsplit("}",1)[-1].lower()
            if key in {XSI+"}schemaLocation",XSI+"}noNamespaceSchemaLocation",XML+"}base"}:
                fail("Schema location and XML base references are prohibited")
            # URI-valued ordinary data is allowed, but obvious resource/stylesheet
            # reference attributes must be empty or a same-document fragment.
            if local in {"href","src","schemaLocation".lower(),"nonamespaceschemalocation","system","stylesheet"} and value.strip() and not value.strip().startswith("#"):
                fail("External resource reference is prohibited")
        number=len(result.nodes)
        result.nodes.append(Node(number,stack[-1] if stack else None,parser.CurrentLineNumber,name,len(attrs)))
        stack.append(number); deepest=max(deepest,len(stack)); attrs_total+=len(attrs)
        for key in ("id","ID",XML+"}id"):
            if key in attrs:
                value=attrs[key]
                ids.setdefault(value,[]).append(parser.CurrentLineNumber)
    def end(*_): stack.pop()
    parser.StartElementHandler=start
    parser.EndElementHandler=end
    try: parser.Parse(data,True)
    except expat.ExpatError as exc:
        # Never include arbitrary error text, document content or paths.
        raise ValueError(f"Malformed XML at line {exc.lineno}, column {exc.offset}") from None
    duplicates=[{"occurrences":len(lines),"lines":lines} for lines in ids.values() if len(lines)>1]
    result.report={"status":"well-formed under local restrictions","byte_count":len(data),
      "element_count":len(result.nodes),"max_depth":deepest,"attribute_count":attrs_total,
      "duplicate_id_groups":len(duplicates),"duplicate_id_evidence":duplicates,
      "notice":"Not schema validation. IDs checked only for exact id, ID and xml:id attribute names; no raw names or values in report."}
    return result

def pretty(data:bytes)->bytes:
    inspect(data)  # Mandatory safety and resource preflight before second parser.
    # minidom preserves namespace prefixes/comments, but indentation can change
    # significant whitespace and CDATA/mixed content serialization.
    try:
        doc=minidom.parseString(data)
        try: return doc.toprettyxml(indent="  ",encoding="utf-8")
        finally: doc.unlink()
    except Exception:
        raise ValueError("Unable to produce a pretty copy") from None

def save_new(path,content):
    p=Path(path)
    if os.name=="nt" and str(p).startswith(("\\\\","//")): raise ValueError("Remote paths are unsupported")
    try:
        with p.open("xb") as f: f.write(content)
    except FileExistsError: raise ValueError("Destination exists; select a new filename") from None
    except OSError: raise ValueError("Unable to save selected destination") from None

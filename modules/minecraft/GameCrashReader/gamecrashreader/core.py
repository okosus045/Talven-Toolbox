"""Recognize known Minecraft Java/Fabric log markers locally."""
from dataclasses import dataclass, asdict
from pathlib import Path
import os
import re
import stat

MAX_BYTES=2*1024*1024
MAX_FINDINGS=300
@dataclass(frozen=True)
class Finding:
    line: int
    category: str
    context: str
    next_step: str

# Context and suggestions are fixed phrases only, never interpolated from input.
RULES=(
("dependency",r"\b(?:Incompatible mods found|Mod resolution encountered an incompatible mod set|ModResolutionException|requires (?:any version|version|a newer version) of|depends on .{0,180} (?:which is missing|not installed)|missing (?:mandatory )?dependenc(?:y|ies))\b","Loader dependency or incompatibility marker","Check the mod metadata and required Fabric Loader/API or dependency versions. Compare against the actual game profile."),
("mod-version",r"\b(?:requires .{0,150}(?:minecraft|fabricloader) .{0,150}(?:version|but)|is incompatible with .{0,100}(?:minecraft|fabric loader)|Mod .{0,160} requires Minecraft)\b","Game or loader version constraint","Compare the exact Minecraft, loader and mod release targets; don't substitute a similarly named release."),
("java-version",r"\b(?:UnsupportedClassVersionError|class file version .{0,80}(?:recognizes|supported)|requires (?:Java|a Java version)|Java version .{0,50}(?:unsupported|too old))\b","Java runtime/class version mismatch","Review the Java executable selected by the launcher and the game/mod release requirements."),
("heap-memory",r"\b(?:OutOfMemoryError\s*:\s*(?:Java heap space|GC overhead limit exceeded)|Java heap space|GC overhead limit exceeded)\b","Java heap exhaustion marker","Check launcher heap allocation and available physical RAM; avoid assigning all system RAM to the game."),
("native-memory",r"\b(?:Native memory allocation \(malloc\) failed|There is insufficient memory for the Java Runtime Environment|OutOfMemoryError\s*:\s*(?:Direct buffer memory|Metaspace|unable to create native thread))\b","Native memory or thread/resource exhaustion","Check available system memory, paging and other applications rather than blindly increasing the Java heap."),
("mixin",r"\b(?:MixinApplyError|MixinTransformerError|InvalidMixinException|InjectionError|Mixin apply (?:for mod .{0,120} )?failed|Critical injection failure|Mixin transformation of .{0,160} failed)\b","Mixin injection or transformation failure","Look for the affected mod and target in the original log locally. Check compatible mod releases and conflicting patches."),
("missing-class",r"\b(?:NoClassDefFoundError|ClassNotFoundException|NoSuchMethodError|NoSuchFieldError|AbstractMethodError)\b","Missing Java class, field or method marker","Check loader/mod dependency and version compatibility. The missing symbol alone does not identify which mod caused it."),
("renderer",r"\b(?:GLFW error|OpenGL error|OpenGLException|GL_INVALID_(?:ENUM|VALUE|OPERATION|FRAMEBUFFER_OPERATION)|Failed to create (?:window|OpenGL context)|Failed to initialize GLFW)\b","Graphics/window initialization or OpenGL error marker","For actual graphics errors, check driver and supported OpenGL version. Compare a clean profile without optional shaders separately."),
("shader",r"\b(?:Shader compilation failed|Failed to compile shader|Failed to link shader|Shader link failed|ShaderCompileException|Could not compile shader)\b","Shader compilation or linking failure","Check the active shader/resource pack and renderer compatibility; test a copied profile with optional shaders disabled."),
("resource",r"\b(?:Resource reload failed|Failed to load (?:resource pack|texture|model)|Failed to bake model)\b","Resource loading or model-baking marker","Check resource-pack and mod resource versions. A missing resource may be unrelated to the crash."),
("world-save",r"\b(?:Failed to load (?:level|world)|Failed to read chunk|ChunkSerializer.{0,80}(?:Exception|error)|Failed to save (?:level|world))\b","World/chunk loading or saving marker","Keep a separate world backup before testing a copied save; don't remove files or downgrade the original world."),
("jvm-launch",r"\b(?:Could not create the Java Virtual Machine|Unrecognized VM option|Invalid maximum heap size|Could not reserve enough space for object heap)\b","JVM launch or heap option failure","Review launch arguments and the selected Java executable before adjusting memory settings."),
("generic-crash",r"\b(?:ReportedException|Encountered an unexpected exception|Minecraft has crashed|Crash Report|Fatal error has been detected by the Java Runtime Environment)\b","General crash marker; no root cause proven","Review the more specific evidence, if any, and original stack trace locally."),
)
COMPILED=tuple((c,re.compile(p,re.I),x,s) for c,p,x,s in RULES)

def read_log(path:str)->str:
    p=Path(path)
    if os.name=="nt" and str(p).startswith(("\\\\","//")):
        raise ValueError("Remote paths are unsupported")
    try:
        if p.is_symlink() or not stat.S_ISREG(p.stat().st_mode):
            raise ValueError("Select a regular local file")
        with p.open("rb") as f: data=f.read(MAX_BYTES+1)
    except OSError: raise ValueError("Unable to read selected file") from None
    if len(data)>MAX_BYTES: raise ValueError("Input exceeds 2 MiB. Select a smaller crash report or copy an excerpt locally.")
    if b"\x00" in data: raise ValueError("Input appears binary; use a plain UTF-8 report")
    try: return data.decode("utf-8-sig")
    except UnicodeError: raise ValueError("Select plain UTF-8 text") from None

def analyze(text:str)->dict:
    if len(text.encode("utf-8",errors="replace"))>MAX_BYTES: raise ValueError("Input exceeds 2 MiB")
    findings=[]; counts={}; omitted=0
    rows=text.splitlines()
    for n,line in enumerate(rows,1):
        for category,pattern,context,step in COMPILED:
            if pattern.search(line):
                counts[category]=counts.get(category,0)+1
                if len(findings)<MAX_FINDINGS: findings.append(Finding(n,category,context,step))
                else: omitted+=1
    return {"line_count":len(rows),"findings_count":len(findings),"omitted_findings":omitted,
            "category_counts":counts,"findings":[asdict(f) for f in findings],
            "notice":"Pattern matches are evidence, not proof of cause. No raw log content, source path or player identity is included."}

"""Geometry calculations and read-only Win32 inventory."""
from dataclasses import dataclass,asdict
import os,json

@dataclass(frozen=True)
class Rect:
    left:int
    top:int
    right:int
    bottom:int
    def __post_init__(self):
        if any(type(x) is not int or abs(x)>2**31 for x in (self.left,self.top,self.right,self.bottom)) or self.right<=self.left or self.bottom<=self.top:
            raise ValueError("Invalid rectangle: need left<right and top<bottom")
    @property
    def width(self):return self.right-self.left
    @property
    def height(self):return self.bottom-self.top
    @property
    def area(self):return self.width*self.height
@dataclass(frozen=True)
class Monitor:
    work:Rect
    display:Rect
    def __post_init__(self):
        a,b=self.work,self.display
        if not (b.left<=a.left<a.right<=b.right and b.top<=a.top<a.bottom<=b.bottom):raise ValueError("Workarea must be contained in display")
@dataclass(frozen=True)
class Window:
    pid:int
    rect:Rect

def overlap(a,b):
    return max(0,min(a.right,b.right)-max(a.left,b.left))*max(0,min(a.bottom,b.bottom)-max(a.top,b.top))
def covered_area(rect,regions):
    # Rectangle union within target, no overcount for overlapping monitor geometry.
    parts=[]
    for r in regions:
        l,t,rr,b=max(rect.left,r.left),max(rect.top,r.top),min(rect.right,r.right),min(rect.bottom,r.bottom)
        if l<rr and t<b:parts.append((l,t,rr,b))
    xs=sorted({x for p in parts for x in (p[0],p[2])});total=0
    for a,b in zip(xs,xs[1:]):
        ys=sorted((p[1],p[3]) for p in parts if p[0]<=a and p[2]>=b)
        span=0;lo=hi=None
        for y,z in ys:
            if hi is None:lo,hi=y,z
            elif y<=hi:hi=max(hi,z)
            else:span+=hi-lo;lo,hi=y,z
        if hi is not None:span+=hi-lo
        total+=(b-a)*span
    return total
def distance_sq(a,b):
    dx=max(b.left-a.right,a.left-b.right,0);dy=max(b.top-a.bottom,a.top-b.bottom,0)
    return dx*dx+dy*dy
def analyze(w,monitors):
    if not monitors or len(monitors)>64:raise ValueError("Need 1–64 monitors")
    r=w.rect
    display_covered=covered_area(r,[m.display for m in monitors]);work_covered=covered_area(r,[m.work for m in monitors])
    display_ratio=display_covered/r.area;work_ratio=work_covered/r.area
    if display_covered==0:status="off_screen"
    elif display_covered<r.area:status="partly_off_screen"
    elif work_covered<r.area:status="outside_workarea"
    else:status="visible_in_workarea"
    n=min(range(len(monitors)),key=lambda i:(-overlap(r,monitors[i].work),distance_sq(r,monitors[i].work),i))
    a=monitors[n].work
    width=min(r.width,a.width);height=min(r.height,a.height)
    x=min(max(r.left,a.left),a.right-width);y=min(max(r.top,a.top),a.bottom-height)
    proposed=Rect(x,y,x+width,y+height)
    # A fully covered multi-monitor window does not need a proposed move.
    return dict(pid=w.pid,rect=asdict(r),display_fraction=round(display_ratio,6),work_fraction=round(work_ratio,6),status=status,
        suggested_monitor=n+1 if status!="visible_in_workarea" else None,proposed_rect=asdict(proposed) if status!="visible_in_workarea" else None)

def review(windows,monitors,source="manual",warnings=()):
    if len(windows)>1024:raise ValueError("Window limit exceeded")
    if not monitors or len(monitors)>64:raise ValueError("Need 1–64 monitors")
    return dict(schema=1,source=source,monitors=[asdict(m) for m in monitors],windows=[analyze(w,monitors) for w in windows],
        warnings=list(warnings),caveat="Rectangles only, not occlusion, user intent, hardware or visibility guarantee. Preview does not modify windows.")

def collect_windows():
    if os.name!="nt":raise OSError("Live collection supported on Windows; use demo/manual mode")
    import ctypes as c
    from ctypes import wintypes as W
    # Fixed system DLLs; no loading through PATH or CWD.
    user=c.WinDLL("user32.dll",winmode=0x800,use_last_error=True)
    dwm=c.WinDLL("dwmapi.dll",winmode=0x800,use_last_error=True)
    class MI(c.Structure):
        _fields_=[("cbSize",W.DWORD),("rcMonitor",W.RECT),("rcWork",W.RECT),("dwFlags",W.DWORD)]
    moncb=c.WINFUNCTYPE(W.BOOL,W.HMONITOR,W.HDC,c.POINTER(W.RECT),W.LPARAM)
    wincb=c.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def api(obj,name,args,ret):
        fn=getattr(obj,name);fn.argtypes=args;fn.restype=ret;return fn
    enum_mon=api(user,"EnumDisplayMonitors",[W.HDC,c.POINTER(W.RECT),moncb,W.LPARAM],W.BOOL)
    info=api(user,"GetMonitorInfoW",[W.HMONITOR,c.POINTER(MI)],W.BOOL)
    enum_win=api(user,"EnumWindows",[wincb,W.LPARAM],W.BOOL)
    visible=api(user,"IsWindowVisible",[W.HWND],W.BOOL)
    iconic=api(user,"IsIconic",[W.HWND],W.BOOL)
    getpid=api(user,"GetWindowThreadProcessId",[W.HWND,c.POINTER(W.DWORD)],W.DWORD)
    getrect=api(user,"GetWindowRect",[W.HWND,c.POINTER(W.RECT)],W.BOOL)
    attr=api(dwm,"DwmGetWindowAttribute",[W.HWND,W.DWORD,c.c_void_p,W.DWORD],c.c_long)
    mons=[];windows=[];warnings=[];skipped=0;truncated=False;monitor_failed=False
    def convert(r):return Rect(r.left,r.top,r.right,r.bottom)
    @moncb
    def mc(handle,dc,r,param):
        nonlocal monitor_failed
        if len(mons)>=64:return False
        d=MI();d.cbSize=c.sizeof(d)
        if info(handle,c.byref(d)):
            try:mons.append(Monitor(convert(d.rcWork),convert(d.rcMonitor)))
            except ValueError:monitor_failed=True
        else:monitor_failed=True
        return True
    @wincb
    def wc(handle,param):
        nonlocal skipped,truncated
        if len(windows)>=1024:truncated=True;return False
        if not visible(handle) or iconic(handle):return True
        cloaked=W.DWORD()
        if attr(handle,14,c.byref(cloaked),c.sizeof(cloaked))==0 and cloaked.value:return True
        pid=W.DWORD()
        if not getpid(handle,c.byref(pid)) or not pid.value:skipped+=1;return True
        r=W.RECT()
        if not getrect(handle,c.byref(r)):skipped+=1;return True
        try:windows.append(Window(pid.value,convert(r)))
        except ValueError:skipped+=1
        return True
    if not enum_mon(None,None,mc,0):
        if len(mons)>=64:raise OSError("Monitor inventory exceeded limit")
        raise OSError("Monitor inventory unavailable")
    if not mons or monitor_failed:raise OSError("Complete monitor geometry unavailable")
    if not enum_win(wc,0) and not truncated:raise OSError("Window inventory unavailable")
    if skipped:warnings.append(f"{skipped} windows omitted: invalid or unreadable geometry")
    if truncated:warnings.append("Window list truncated to 1024")
    warnings.append("GetWindowRect can include invisible resize borders and DPI virtualization; geometry may be approximate. Minimized and known cloaked windows omitted; cloaking may be unknown when DWM query fails.")
    return review(windows,mons,"windows_geometry",warnings)

def demo():
    return review([Window(0,Rect(-380,80,-80,580)),Window(0,Rect(680,100,1070,510)),Window(0,Rect(90,80,480,460))],
        [Monitor(Rect(0,0,800,550),Rect(0,0,800,600))],"synthetic_demo")
def write_report(path,report):
    with open(path,"x",encoding="utf-8") as f:json.dump(report,f,indent=2,allow_nan=False)

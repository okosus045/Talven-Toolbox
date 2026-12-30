"""Exact SMPTE-style label arithmetic; no audiovisual media access."""
from dataclasses import dataclass
from fractions import Fraction
from decimal import Decimal,localcontext
import re

MAX_FRAME=10**12
@dataclass(frozen=True)
class Rate:
    nominal:int
    exact:Fraction
    drop:int=0
RATES={
    "23.976":Rate(24,Fraction(24000,1001)),
    "24":Rate(24,Fraction(24)),
    "25":Rate(25,Fraction(25)),
    "29.97":Rate(30,Fraction(30000,1001),2),
    "30":Rate(30,Fraction(30)),
    "50":Rate(50,Fraction(50)),
    "59.94":Rate(60,Fraction(60000,1001),4),
    "60":Rate(60,Fraction(60)),
}
def rate_of(name,drop=False):
    if name not in RATES:raise ValueError("Unsupported frame rate")
    r=RATES[name]
    if drop and not r.drop:raise ValueError("Drop-frame supported only at 29.97 and 59.94")
    return r
def bounded(n):
    if type(n) is not int or not 0<=n<=MAX_FRAME:raise ValueError("Frame number must be a nonnegative integer up to 10^12")
    return n
def parse(label,name,drop=False):
    r=rate_of(name,drop)
    # Hours can exceed 23: elapsed timeline, deliberately no 24h wrap.
    m=re.fullmatch(r"(\d{2,9}):([0-5]\d):([0-5]\d)([:;])(\d{2})",label,flags=re.ASCII)
    if not m:raise ValueError("Use HH:MM:SS:FF or HH:MM:SS;FF (drop)")
    h,minute,second,sep,f=m.groups();h,minute,second,f=map(int,(h,minute,second,f))
    if (sep==";")!=drop:raise ValueError("Timecode separator must match selected drop mode")
    if f>=r.nominal:raise ValueError("Frame label exceeds nominal rate")
    if drop and minute%10 and second==0 and f<r.drop:raise ValueError("Nonexistent drop-frame label")
    minutes=h*60+minute
    n=((minutes*60+second)*r.nominal+f)
    if drop:n-=r.drop*(minutes-minutes//10)
    return bounded(n)
def format_tc(frame,name,drop=False):
    frame=bounded(frame);r=rate_of(name,drop)
    n=frame
    if drop:
        per10=r.nominal*600-r.drop*9
        permin=r.nominal*60-r.drop
        blocks,rest=divmod(n,per10)
        n+=r.drop*9*blocks
        if rest>=r.drop:n+=r.drop*((rest-r.drop)//permin)
    sec,f=divmod(n,r.nominal);h,sec=divmod(sec,3600);m,s=divmod(sec,60)
    return f"{h:02d}:{m:02d}:{s:02d}{';' if drop else ':'}{f:02d}"
def parse_seconds(s):
    if len(s)>80 or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\d+/\d+)",s,flags=re.ASCII):raise ValueError("Use exact seconds such as 1.25 or 1001/30000")
    try:v=Fraction(s)
    except ZeroDivisionError:raise ValueError("Seconds denominator cannot be zero") from None
    if v<0:raise ValueError("Seconds must be nonnegative")
    return v
def from_seconds(s,name,rounding="exact"):
    r=rate_of(name);n=parse_seconds(s)*r.exact
    if rounding=="exact":
        if n.denominator!=1:raise ValueError("Seconds do not land on a frame; choose floor, ceil or nearest")
        frame=n.numerator
    elif rounding=="floor":frame=n.numerator//n.denominator
    elif rounding=="ceil":frame=-(-n.numerator//n.denominator)
    elif rounding=="nearest":frame=(2*n.numerator+n.denominator)//(2*n.denominator)
    else:raise ValueError("Unknown rounding policy")
    return bounded(frame)
def result(frame,name,drop=False):
    r=rate_of(name,drop);n=bounded(frame);seconds=Fraction(n)/r.exact
    with localcontext() as ctx:
        ctx.prec=50
        approx=format(Decimal(seconds.numerator)/Decimal(seconds.denominator),".9f")
    return dict(frame=n,timecode=format_tc(n,name,drop),rate=str(r.exact),drop_frame=drop,
        seconds_exact=str(seconds),seconds_decimal=approx,decimal_is_approximate=True)
def offset(label,delta,name,drop=False):
    if type(delta) is not int:raise ValueError("Frame offset must be integer")
    return result(bounded(parse(label,name,drop)+delta),name,drop)
def duration(start,end,name,drop=False,inclusive=False):
    a=parse(start,name,drop);b=parse(end,name,drop)
    if b<a:raise ValueError("End precedes start")
    r=result(b-a+int(inclusive),name,drop)
    r["range_method"]="inclusive both endpoints" if inclusive else "end-exclusive"
    return r

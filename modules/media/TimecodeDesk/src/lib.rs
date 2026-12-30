use num_bigint::BigInt;
use num_rational::BigRational;
use num_traits::{ToPrimitive, Zero};
use serde::Serialize;

pub const MAX_FRAME: u64 = 1_000_000_000_000;
pub const RATES: [&str; 8] = ["23.976", "24", "25", "29.97", "30", "50", "59.94", "60"];
#[derive(Clone, Copy, Debug)]
pub struct Rate {
    pub nominal: u64,
    pub num: u64,
    pub den: u64,
    pub skip: u64,
}
pub fn rate(name: &str, drop: bool) -> Result<Rate, String> {
    let (nominal, num, den, skip) = match name {
        "23.976" => (24, 24000, 1001, 0),
        "24" => (24, 24, 1, 0),
        "25" => (25, 25, 1, 0),
        "29.97" => (30, 30000, 1001, 2),
        "30" => (30, 30, 1, 0),
        "50" => (50, 50, 1, 0),
        "59.94" => (60, 60000, 1001, 4),
        "60" => (60, 60, 1, 0),
        _ => return Err("Unsupported frame rate".into()),
    };
    if drop && skip == 0 {
        return Err("Drop-frame supported only at 29.97 and 59.94".into());
    }
    Ok(Rate {
        nominal,
        num,
        den,
        skip,
    })
}
fn bound(n: i128) -> Result<u64, String> {
    if n < 0 || n > MAX_FRAME as i128 {
        Err("Frame number must be a nonnegative integer up to 10^12".into())
    } else {
        Ok(n as u64)
    }
}
fn digits(s: &str, min: usize, max: usize) -> bool {
    s.len() >= min && s.len() <= max && s.bytes().all(|b| b.is_ascii_digit())
}
pub fn parse(label: &str, name: &str, drop: bool) -> Result<u64, String> {
    let r = rate(name, drop)?;
    let mut parts = label.splitn(3, ':');
    let h = parts.next().unwrap_or("");
    let m = parts.next().unwrap_or("");
    let rem = parts.next().unwrap_or("");
    let sep = if drop { ';' } else { ':' };
    let (s, f) = rem
        .split_once(sep)
        .ok_or("Timecode separator must match selected drop mode")?;
    if !digits(h, 2, 9) || !digits(m, 2, 2) || !digits(s, 2, 2) || !digits(f, 2, 2) {
        return Err("Use HH:MM:SS:FF or HH:MM:SS;FF (drop)".into());
    }
    let [h, m, s, f] = [h, m, s, f].map(|x| x.parse::<u64>().unwrap());
    if m >= 60 || s >= 60 || f >= r.nominal {
        return Err("Minute, second or frame label out of range".into());
    }
    if drop && m % 10 != 0 && s == 0 && f < r.skip {
        return Err("Nonexistent drop-frame label".into());
    }
    let minutes = h * 60 + m;
    let mut n = ((minutes * 60 + s) * r.nominal + f) as i128;
    if drop {
        n -= (r.skip * (minutes - minutes / 10)) as i128;
    }
    bound(n)
}
pub fn format_tc(frame: u64, name: &str, drop: bool) -> Result<String, String> {
    let r = rate(name, drop)?;
    let mut n = bound(frame as i128)?;
    if drop {
        let per10 = r.nominal * 600 - r.skip * 9;
        let permin = r.nominal * 60 - r.skip;
        let blocks = n / per10;
        let rest = n % per10;
        n += r.skip * 9 * blocks;
        if rest >= r.skip {
            n += r.skip * ((rest - r.skip) / permin);
        }
    }
    let sec = n / r.nominal;
    let f = n % r.nominal;
    let h = sec / 3600;
    let m = sec / 60 % 60;
    let s = sec % 60;
    Ok(format!(
        "{h:02}:{m:02}:{s:02}{}{f:02}",
        if drop { ';' } else { ':' }
    ))
}
fn uint(s: &str) -> Result<BigInt, String> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return Err("Use exact seconds such as 1.25 or 1001/30000".into());
    }
    s.parse::<BigInt>().map_err(|_| "Invalid integer".into())
}
pub fn parse_seconds(raw: &str) -> Result<BigRational, String> {
    if raw.len() > 80 {
        return Err("Seconds input exceeds 80 characters".into());
    }
    let neg = raw.starts_with('-');
    let s = raw
        .strip_prefix('-')
        .or_else(|| raw.strip_prefix('+'))
        .unwrap_or(raw);
    let (n, d) = if let Some((a, b)) = s.split_once('/') {
        (uint(a)?, uint(b)?)
    } else if let Some((a, b)) = s.split_once('.') {
        let av = uint(a)?;
        let bv = uint(b)?;
        let den = BigInt::from(10).pow(b.len() as u32);
        (av * &den + bv, den)
    } else {
        (uint(s)?, BigInt::from(1))
    };
    if d.is_zero() {
        return Err("Seconds denominator cannot be zero".into());
    }
    if neg && !n.is_zero() {
        return Err("Seconds must be nonnegative".into());
    }
    Ok(BigRational::new(n, d))
}
pub fn from_seconds(s: &str, name: &str, rounding: &str) -> Result<u64, String> {
    let r = rate(name, false)?;
    let n = parse_seconds(s)? * BigRational::new(BigInt::from(r.num), BigInt::from(r.den));
    let numerator = n.numer();
    let denominator = n.denom();
    let quotient = numerator / denominator;
    let rem = numerator % denominator;
    let frame = match rounding {
        "exact" => {
            if !rem.is_zero() {
                return Err("Seconds do not land on a frame; choose floor, ceil or nearest".into());
            }
            quotient
        }
        "floor" => quotient,
        "ceil" => quotient + if rem.is_zero() { 0 } else { 1 },
        "nearest" => quotient + if rem * 2 >= *denominator { 1 } else { 0 },
        _ => return Err("Unknown rounding policy".into()),
    };
    let v = frame
        .to_u64()
        .ok_or("Frame number must be a nonnegative integer up to 10^12")?;
    bound(v as i128)
}
fn fraction_string(n: BigRational) -> String {
    if n.denom() == &BigInt::from(1) {
        n.numer().to_string()
    } else {
        format!("{}/{}", n.numer(), n.denom())
    }
}
#[derive(Debug, Serialize, PartialEq, Eq)]
pub struct Output {
    pub frame: u64,
    pub timecode: String,
    pub rate: String,
    pub drop_frame: bool,
    pub seconds_exact: String,
    pub seconds_decimal: String,
    pub decimal_is_approximate: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub range_method: Option<&'static str>,
}
pub fn result(frame: u64, name: &str, drop: bool) -> Result<Output, String> {
    let r = rate(name, drop)?;
    let frame = bound(frame as i128)?;
    let seconds = BigRational::new(BigInt::from(frame) * r.den, BigInt::from(r.num));
    // Nine decimal places, round-half-even to match Decimal formatting.
    let scaled = frame as u128 * r.den as u128 * 1_000_000_000;
    let d = r.num as u128;
    let q = scaled / d;
    let rem = scaled % d;
    let rounded = q + u128::from(2 * rem > d || (2 * rem == d && q % 2 == 1));
    Ok(Output {
        frame,
        timecode: format_tc(frame, name, drop)?,
        rate: fraction_string(BigRational::new(r.num.into(), r.den.into())),
        drop_frame: drop,
        seconds_exact: fraction_string(seconds),
        seconds_decimal: format!("{}.{:09}", rounded / 1_000_000_000, rounded % 1_000_000_000),
        decimal_is_approximate: true,
        range_method: None,
    })
}
pub fn offset(label: &str, delta: i128, name: &str, drop: bool) -> Result<Output, String> {
    let x = (parse(label, name, drop)? as i128)
        .checked_add(delta)
        .ok_or("Offset out of range")?;
    result(bound(x)?, name, drop)
}
pub fn duration(
    start: &str,
    end: &str,
    name: &str,
    drop: bool,
    inclusive: bool,
) -> Result<Output, String> {
    let a = parse(start, name, drop)?;
    let b = parse(end, name, drop)?;
    if b < a {
        return Err("End precedes start".into());
    }
    let mut out = result(b - a + u64::from(inclusive), name, drop)?;
    out.range_method = Some(if inclusive {
        "inclusive both endpoints"
    } else {
        "end-exclusive"
    });
    Ok(out)
}

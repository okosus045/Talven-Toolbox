mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeSet, path::Path};
#[derive(Clone, Debug)]
pub struct Options {
    pub columns: Vec<usize>,
    pub trim: bool,
    pub include_range: bool,
}
#[derive(Serialize, Debug)]
pub struct Column {
    pub index: usize,
    pub empty: usize,
    pub invalid: usize,
    pub finite: usize,
    pub overflow: usize,
    pub underflow_zero: usize,
    pub plain: usize,
    pub scientific: usize,
    pub lexical_integer_outside_safe: usize,
    pub significant_digits_over_15: usize,
    pub mixed_notation: bool,
    pub finite_min: Option<f64>,
    pub finite_max: Option<f64>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: Vec<Column>,
    pub notice: &'static str,
}
fn grammar(s: &str) -> Option<(bool, usize, bool, bool)> {
    let s = s.strip_prefix(['+', '-']).unwrap_or(s);
    let mut ex = s.split(['e', 'E']);
    let mant = ex.next()?;
    let exponent = ex.next();
    if ex.next().is_some() {
        return None;
    }
    if let Some(e) = exponent {
        let e = e.strip_prefix(['+', '-']).unwrap_or(e);
        if e.is_empty() || !e.bytes().all(|c| c.is_ascii_digit()) {
            return None;
        }
    }
    let mut parts = mant.split('.');
    let a = parts.next()?;
    let frac = parts.next();
    if parts.next().is_some()
        || a.is_empty() && frac.is_none_or(str::is_empty)
        || !a
            .bytes()
            .chain(frac.unwrap_or("").bytes())
            .all(|b| b.is_ascii_digit())
    {
        return None;
    }
    let digits: Vec<_> = a.bytes().chain(frac.unwrap_or("").bytes()).collect();
    let sig = digits.iter().skip_while(|&&d| d == b'0').count();
    Some((
        exponent.is_some(),
        sig,
        sig > 0,
        frac.is_none() && exponent.is_none(),
    ))
}
pub fn inspect(p: &Path, o: &Options) -> Result<Report, String> {
    let mut seen = BTreeSet::new();
    if o.columns.is_empty()
        || o.columns.len() > 128
        || o.columns
            .iter()
            .any(|&i| i == 0 || i > 256 || !seen.insert(i))
    {
        return Err("Choose distinct one-based columns".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid header")?.len();
    if width > 256 || o.columns.iter().any(|&i| i > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut r=Report{rows:0,columns:o.columns.iter().map(|&index|Column{index,empty:0,invalid:0,finite:0,overflow:0,underflow_zero:0,plain:0,scientific:0,lexical_integer_outside_safe:0,significant_digits_over_15:0,mixed_notation:false,finite_min:None,finite_max:None}).collect(),notice:"Binary64/f64 approximate parseability only. >15 significant digits is review signal, not proof of loss. Integer safe range ±(2^53−1); scientific and plain notation counts overlap numeric flags. Optional finite min/max approximate; not exact decimal arithmetic."};
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * o.columns.len() > 1_000_000 {
            return Err("Row/cell limit exceeded".into());
        }
        for c in &mut r.columns {
            let raw = row.get(c.index - 1).ok_or("Missing column")?;
            if raw.len() > 128 * 1024 {
                return Err("Cell limit exceeded".into());
            }
            let s = if o.trim { raw.trim() } else { raw };
            if s.is_empty() {
                c.empty += 1;
                continue;
            }
            let Some((scientific, digits, nonzero, integer)) = grammar(s) else {
                c.invalid += 1;
                continue;
            };
            if scientific {
                c.scientific += 1
            } else {
                c.plain += 1
            }
            if digits > 15 {
                c.significant_digits_over_15 += 1
            }
            if integer {
                let abs = s
                    .strip_prefix(['+', '-'])
                    .unwrap_or(s)
                    .trim_start_matches('0');
                if !abs.is_empty()
                    && abs
                        .parse::<u64>()
                        .map(|n| n > 9_007_199_254_740_991)
                        .unwrap_or(true)
                {
                    c.lexical_integer_outside_safe += 1
                }
            }
            match s.parse::<f64>() {
                Ok(x) if x.is_finite() => {
                    c.finite += 1;
                    if x == 0. && nonzero {
                        c.underflow_zero += 1
                    }
                    if o.include_range {
                        c.finite_min = Some(c.finite_min.map_or(x, |v| v.min(x)));
                        c.finite_max = Some(c.finite_max.map_or(x, |v| v.max(x)));
                    }
                }
                Ok(_) => c.overflow += 1,
                Err(_) => c.invalid += 1,
            }
        }
    }
    for c in &mut r.columns {
        c.mixed_notation = c.plain > 0 && c.scientific > 0;
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

pub mod table;
use num_bigint::{BigInt, Sign};
use num_traits::{One, Signed, Zero};
use serde::Serialize;
use std::{
    collections::{HashMap, HashSet},
    fs::OpenOptions,
    io::Write,
    path::Path,
};
pub use table::*;
const MAX_GROUPS: usize = 10_000;
pub const MAX_PREVIEW: usize = 100;
fn pow(n: u32) -> BigInt {
    BigInt::from(10).pow(n)
}
#[derive(Clone, Debug)]
pub struct Number {
    pub fixed: BigInt,
    exp: i32,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum NumericState {
    Missing,
    Invalid,
}
pub fn parse_number(value: &str) -> std::result::Result<Number, NumericState> {
    let s = value.trim();
    if s.is_empty() {
        return Err(NumericState::Missing);
    }
    if s.len() > 100 {
        return Err(NumericState::Invalid);
    }
    let sbytes = s.as_bytes();
    let sign = if sbytes[0] == b'-' { -1 } else { 1 };
    let s = if matches!(sbytes[0], b'+' | b'-') {
        &s[1..]
    } else {
        s
    };
    let mut pieces = s.split(['e', 'E']);
    let mantissa = pieces.next().unwrap();
    let e = match pieces.next() {
        None => 0,
        Some(t) => t.parse::<i32>().map_err(|_| NumericState::Invalid)?,
    };
    if pieces.next().is_some() {
        return Err(NumericState::Invalid);
    }
    let mut digits = String::new();
    let mut fraction = 0i32;
    let mut dot = false;
    for c in mantissa.bytes() {
        if c == b'.' && !dot {
            dot = true;
        } else if c.is_ascii_digit() {
            digits.push(c as char);
            if dot {
                fraction += 1;
            }
        } else {
            return Err(NumericState::Invalid);
        }
    }
    if digits.is_empty() {
        return Err(NumericState::Invalid);
    }
    let exp = e.checked_sub(fraction).ok_or(NumericState::Invalid)?;
    if !(-100..=100).contains(&exp) {
        return Err(NumericState::Invalid);
    }
    let significant = digits.trim_start_matches('0');
    let adjusted = exp + (significant.len().max(1) as i32 - 1);
    if !(-100..=100).contains(&adjusted) {
        return Err(NumericState::Invalid);
    }
    let coeff = BigInt::parse_bytes(digits.as_bytes(), 10).ok_or(NumericState::Invalid)? * sign;
    Ok(Number {
        fixed: coeff * pow((exp + 100) as u32),
        exp,
    })
}
fn format_scaled(value: &BigInt, scale: i32) -> String {
    let negative = value.sign() == Sign::Minus;
    let mut s = value.abs().to_str_radix(10);
    if scale <= 0 && !value.is_zero() {
        s.push_str(&"0".repeat((-scale) as usize));
    } else if scale > 0 {
        let scale = scale as usize;
        if s.len() <= scale {
            s = "0".repeat(scale + 1 - s.len()) + &s;
        }
        s.insert(s.len() - scale, '.');
    }
    if negative {
        s.insert(0, '-');
    }
    s
}
fn number_text(value: &BigInt, exp: i32) -> String {
    let coeff = value / pow((100 + exp) as u32);
    format_scaled(&coeff, -exp)
}
fn mean_text(value: &BigInt, count: usize, exp: i32) -> String {
    if value.is_zero() {
        return format_scaled(value, (-exp).max(0));
    }
    let a = value.abs();
    let den = BigInt::from(count) * pow(100);
    let mut order = a.to_str_radix(10).len() as i32 - den.to_str_radix(10).len() as i32;
    if if order >= 0 {
        a < (&den * pow(order as u32))
    } else {
        (&a * pow((-order) as u32)) < den
    } {
        order -= 1;
    }
    let scale = 27 - order;
    let (n, d) = if scale >= 0 {
        (a * pow(scale as u32), den)
    } else {
        (a, den * pow((-scale) as u32))
    };
    let mut q = &n / &d;
    let rem = &n % &d;
    let exact = rem.is_zero();
    let twice = rem * 2;
    let odd = (&q % BigInt::from(2)) == BigInt::one();
    if twice > d || twice == d && odd {
        q += 1;
    }
    if value.sign() == Sign::Minus {
        q = -q;
    }
    let mut s = format_scaled(&q, scale);
    if exact && s.contains('.') {
        let min_scale = ((-exp).max(0) as usize).min(scale.max(0) as usize);
        while s.ends_with('0')
            && s.split_once('.')
                .is_some_and(|(_, frac)| frac.len() > min_scale)
        {
            s.pop();
        }
        if s.ends_with('.') {
            s.pop();
        }
    }
    s
}
#[derive(Clone, Debug)]
pub struct Group {
    pub rows: usize,
    pub valid: usize,
    pub missing: usize,
    pub invalid: usize,
    total: BigInt,
    exp: i32,
    min: Option<Number>,
    max: Option<Number>,
}
impl Default for Group {
    fn default() -> Self {
        Self {
            rows: 0,
            valid: 0,
            missing: 0,
            invalid: 0,
            total: BigInt::zero(),
            exp: 0,
            min: None,
            max: None,
        }
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub rows: usize,
    pub groups: usize,
    pub group_columns: usize,
    pub numeric_selected: bool,
    pub valid_numeric_rows: usize,
    pub missing_numeric_rows: usize,
    pub invalid_numeric_rows: usize,
    pub rows_with_blank_group: usize,
    pub separator: String,
}
#[derive(Clone, Debug)]
pub struct Aggregates {
    pub report: Report,
    pub groups: Vec<(Vec<String>, Group)>,
}
pub fn aggregate(table: &Table, columns: &[String], numeric: Option<&str>) -> Result<Aggregates> {
    if columns.is_empty() || columns.iter().collect::<HashSet<_>>().len() != columns.len() {
        return Err("Choose distinct group columns".into());
    }
    let indices = columns
        .iter()
        .map(|x| {
            table
                .headers
                .iter()
                .position(|h| h == x)
                .ok_or("Unknown group column")
        })
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let ni = if let Some(n) = numeric {
        if columns.iter().any(|g| g == n) {
            return Err("Numeric column must not be a group column".into());
        }
        Some(
            table
                .headers
                .iter()
                .position(|h| h == n)
                .ok_or("Unknown numeric column")?,
        )
    } else {
        None
    };
    let mut map = HashMap::<Vec<String>, usize>::new();
    let mut groups: Vec<(Vec<String>, Group)> = vec![];
    let mut r = Report {
        rows: table.rows.len(),
        groups: 0,
        group_columns: columns.len(),
        numeric_selected: numeric.is_some(),
        valid_numeric_rows: 0,
        missing_numeric_rows: 0,
        invalid_numeric_rows: 0,
        rows_with_blank_group: 0,
        separator: table.delimiter.clone(),
    };
    for row in &table.rows {
        let key = indices.iter().map(|i| row[*i].clone()).collect::<Vec<_>>();
        if key.iter().any(|v| v.trim().is_empty()) {
            r.rows_with_blank_group += 1;
        }
        let i = if let Some(i) = map.get(&key) {
            *i
        } else {
            if groups.len() >= MAX_GROUPS {
                return Err("Group limit exceeded (10,000)".into());
            }
            let i = groups.len();
            map.insert(key.clone(), i);
            groups.push((key, Group::default()));
            i
        };
        let g = &mut groups[i].1;
        g.rows += 1;
        if let Some(i) = ni {
            match parse_number(&row[i]) {
                Ok(n) => {
                    r.valid_numeric_rows += 1;
                    g.valid += 1;
                    g.exp = g.exp.min(n.exp);
                    g.total += &n.fixed;
                    if g.min.as_ref().is_none_or(|x| n.fixed < x.fixed) {
                        g.min = Some(n.clone());
                    }
                    if g.max.as_ref().is_none_or(|x| n.fixed > x.fixed) {
                        g.max = Some(n);
                    }
                }
                Err(NumericState::Missing) => {
                    g.missing += 1;
                    r.missing_numeric_rows += 1;
                }
                Err(NumericState::Invalid) => {
                    g.invalid += 1;
                    r.invalid_numeric_rows += 1;
                }
            }
        }
    }
    r.groups = groups.len();
    Ok(Aggregates { report: r, groups })
}
pub fn group_record(key: &[String], g: &Group, numeric: bool) -> serde_json::Value {
    let mut value = serde_json::json!({"labels":key,"count":g.rows});
    if numeric {
        let sum = if g.valid > 0 {
            number_text(&g.total, g.exp)
        } else {
            String::new()
        };
        value["valid_numeric"] = g.valid.into();
        value["missing_numeric"] = g.missing.into();
        value["invalid_numeric"] = g.invalid.into();
        value["sum"] = sum.clone().into();
        value["min"] = g
            .min
            .as_ref()
            .map(|n| number_text(&n.fixed, n.exp))
            .unwrap_or_default()
            .into();
        value["max"] = g
            .max
            .as_ref()
            .map(|n| number_text(&n.fixed, n.exp))
            .unwrap_or_default()
            .into();
        value["mean_decimal"] = if g.valid > 0 {
            mean_text(&g.total, g.valid, g.exp)
        } else {
            String::new()
        }
        .into();
        value["mean_exact_numerator"] = sum.into();
        value["mean_exact_denominator"] = if g.valid > 0 {
            g.valid.into()
        } else {
            "".into()
        };
    }
    value
}
pub fn escape(s: &str) -> String {
    if s.starts_with(['\t', '\r', '\n']) || s.trim_start().starts_with(['=', '+', '-', '@']) {
        format!("'{s}")
    } else {
        s.into()
    }
}
fn field(s: &str) -> String {
    if s.contains([',', '"', '\n', '\r']) {
        format!("\"{}\"", s.replace('"', "\"\""))
    } else {
        s.into()
    }
}
fn line(values: &[String]) -> Vec<u8> {
    (values
        .iter()
        .map(|s| field(s))
        .collect::<Vec<_>>()
        .join(",")
        + "\r\n")
        .into_bytes()
}
pub fn export(path: &Path, columns: &[String], a: &Aggregates) -> Result<()> {
    let mut metrics = vec!["count"];
    if a.report.numeric_selected {
        metrics.extend([
            "valid_numeric",
            "missing_numeric",
            "invalid_numeric",
            "sum",
            "min",
            "max",
            "mean_decimal",
            "mean_exact_numerator",
            "mean_exact_denominator",
        ]);
    }
    let mut names = columns
        .iter()
        .enumerate()
        .map(|(i, n)| escape(&format!("group_{}: {n}", i + 1)))
        .collect::<Vec<_>>();
    names.extend(metrics.iter().map(|s| s.to_string()));
    let header = line(&names);
    let make_row = |key: &Vec<String>, g: &Group| {
        let v = group_record(key, g, a.report.numeric_selected);
        let mut row = key.iter().map(|s| escape(s)).collect::<Vec<_>>();
        row.extend(metrics.iter().map(|m| {
            if let Some(s) = v[*m].as_str() {
                s.to_string()
            } else {
                v[*m].to_string()
            }
        }));
        line(&row)
    };
    let mut size = 3 + header.len();
    for (k, g) in &a.groups {
        size += make_row(k, g).len();
        if size > 64 * 1024 * 1024 {
            return Err("Output CSV exceeds 64 MiB limit".into());
        }
    }
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new output")?;
    f.write_all(&[0xef, 0xbb, 0xbf])
        .and_then(|_| f.write_all(&header))
        .map_err(|_| "Cannot write output")?;
    for (k, g) in &a.groups {
        f.write_all(&make_row(k, g))
            .map_err(|_| "Cannot write output")?;
    }
    Ok(())
}
pub fn save_report(path: &Path, r: &Report) -> Result<()> {
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new report")?;
    serde_json::to_writer_pretty(&mut f, r).map_err(|_| "Cannot write report")?;
    f.write_all(b"\n").map_err(|_| "Cannot write report".into())
}

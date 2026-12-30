mod fileguard;
mod local;
use chrono::{DateTime, NaiveDate};
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
#[derive(Serialize, Debug)]
pub struct Column {
    pub index: usize,
    pub distribution: BTreeMap<&'static str, usize>,
    pub suggested: &'static str,
    pub nullable: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: Vec<Column>,
    pub notice: &'static str,
}
fn kind(s: &str) -> &'static str {
    if s.is_empty() {
        return "empty";
    }
    if s.eq_ignore_ascii_case("true") || s.eq_ignore_ascii_case("false") {
        return "boolean";
    }
    if s.len() == 10
        && NaiveDate::parse_from_str(s, "%Y-%m-%d")
            .ok()
            .is_some_and(|d| d.format("%Y-%m-%d").to_string() == s)
    {
        return "date";
    }
    if DateTime::parse_from_rfc3339(s).is_ok() {
        return "timestamp";
    }
    let d = s.strip_prefix(['+', '-']).unwrap_or(s);
    if d.len() > 1 && d.starts_with('0') && d.as_bytes()[1].is_ascii_digit() {
        return "text";
    }
    if s.parse::<i64>().is_ok() {
        return "integer_i64";
    }
    if s.bytes().any(|b| matches!(b, b'.' | b'e' | b'E'))
        && s.parse::<f64>().ok().is_some_and(f64::is_finite)
    {
        return "numeric_candidate";
    }
    "text"
}
fn suggest(m: &BTreeMap<&str, usize>) -> &'static str {
    let types: Vec<_> = m.keys().filter(|&&k| k != "empty").copied().collect();
    match types.as_slice() {
        [] => "unknown_empty",
        ["boolean"] => "boolean",
        ["date"] => "date",
        ["timestamp"] => "timestamp_with_offset",
        ["integer_i64"] => "integer_i64",
        ["numeric_candidate"] | ["integer_i64", "numeric_candidate"] => {
            "decimal_or_float_review_precision"
        }
        _ => "text_or_mixed_review",
    }
}
pub fn inspect(p: &Path, cols: &[usize], trim: bool) -> Result<Report, String> {
    let mut seen = BTreeSet::new();
    if cols.is_empty()
        || cols.len() > 64
        || cols.iter().any(|&i| i == 0 || i > 256 || !seen.insert(i))
    {
        return Err("Choose distinct one-based columns (1–64)".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid CSV header")?.len();
    if width > 256 || cols.iter().any(|&i| i > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut r=Report{rows:0,columns:cols.iter().map(|&index|Column{index,distribution:BTreeMap::new(),suggested:"unknown_empty",nullable:false}).collect(),notice:"Parseability only, not intended meaning or safe schema. IDs/leading zero codes kept text; numeric candidates require precision review. Empty ≠ necessarily null. No conversion/values/header names."};
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * cols.len() > 1_000_000 {
            return Err("Record/cell limit exceeded".into());
        }
        for c in &mut r.columns {
            let x = row.get(c.index - 1).ok_or("Missing column")?;
            if x.len() > 128 * 1024 {
                return Err("Selected cell too large".into());
            }
            let k = kind(if trim { x.trim() } else { x });
            *c.distribution.entry(k).or_insert(0) += 1;
        }
    }
    for c in &mut r.columns {
        c.suggested = suggest(&c.distribution);
        c.nullable = c.distribution.contains_key("empty");
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

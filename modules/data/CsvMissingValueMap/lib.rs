mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeSet, path::Path};
#[derive(Clone, Debug)]
pub struct Options {
    pub columns: Vec<usize>,
    pub markers: Vec<String>,
    pub trim: bool,
    pub ignore_case: bool,
}
#[derive(Serialize, Debug)]
pub struct Column {
    pub index: usize,
    pub missing: usize,
    pub present: usize,
}
#[derive(Serialize, Debug)]
pub struct Row {
    pub record: usize,
    pub missing_columns: Vec<usize>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub complete_rows: usize,
    pub incomplete_rows: usize,
    pub columns: Vec<Column>,
    pub detail: Vec<Row>,
    pub omitted_rows: usize,
    pub notice: &'static str,
}
fn norm(s: &str, o: &Options) -> String {
    let s = if o.trim { s.trim() } else { s };
    if o.ignore_case {
        s.to_lowercase()
    } else {
        s.into()
    }
}
pub fn inspect(p: &Path, o: &Options) -> Result<Report, String> {
    let mut seen = BTreeSet::new();
    if o.columns.is_empty()
        || o.columns.len() > 64
        || o.columns
            .iter()
            .any(|&i| i == 0 || i > 256 || !seen.insert(i))
        || o.markers.len() > 32
        || o.markers.iter().any(|s| s.len() > 512)
    {
        return Err("Invalid column/marker options".into());
    }
    let markers: BTreeSet<_> = if o.markers.is_empty() {
        [String::new()].into_iter().collect()
    } else {
        o.markers.iter().map(|s| norm(s, o)).collect()
    };
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid header")?.len();
    if width > 256 || o.columns.iter().any(|&i| i > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut r=Report{rows:0,complete_rows:0,incomplete_rows:0,columns:o.columns.iter().map(|&index|Column{index,missing:0,present:0}).collect(),detail:vec![],omitted_rows:0,notice:"Missing means exact configured marker after optional trim/lowercase, not actual null semantics. Header excluded; records may contain quoted newlines. No raw fields or markers."};
    for row in csv.records() {
        let row = row.map_err(|_| "Malformed/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * o.columns.len() > 1_000_000 {
            return Err("Row/cell limit exceeded".into());
        }
        let mut missing = vec![];
        for c in &mut r.columns {
            let x = row.get(c.index - 1).ok_or("Missing column")?;
            if x.len() > 128 * 1024 {
                return Err("Cell limit exceeded".into());
            }
            if markers.contains(&norm(x, o)) {
                c.missing += 1;
                missing.push(c.index)
            } else {
                c.present += 1
            }
        }
        if missing.is_empty() {
            r.complete_rows += 1
        } else {
            r.incomplete_rows += 1
        }
        if r.detail.len() < 20_000 {
            r.detail.push(Row {
                record: r.rows,
                missing_columns: missing,
            })
        } else {
            r.omitted_rows += 1
        }
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

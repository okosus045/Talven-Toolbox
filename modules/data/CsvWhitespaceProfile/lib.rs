mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeSet, path::Path};
#[derive(Serialize, Debug)]
pub struct Column {
    pub index: usize,
    pub empty: usize,
    pub whitespace_only: usize,
    pub leading: usize,
    pub trailing: usize,
    pub contains_tab: usize,
    pub contains_linebreak: usize,
    pub trim_changes: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: Vec<Column>,
    pub notice: &'static str,
}
pub fn profile(p: &Path, cols: &[usize]) -> Result<Report, String> {
    let mut seen = BTreeSet::new();
    if cols.is_empty()
        || cols.len() > 128
        || cols.iter().any(|&i| i == 0 || i > 256 || !seen.insert(i))
    {
        return Err("Choose distinct one-based columns".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid header")?.len();
    if width > 256 || cols.iter().any(|&i| i > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut r=Report{rows:0,columns:cols.iter().map(|&index|Column{index,empty:0,whitespace_only:0,leading:0,trailing:0,contains_tab:0,contains_linebreak:0,trim_changes:0}).collect(),notice:"Parsed data cells only, Unicode whitespace (not all invisible characters); empty distinct from whitespace-only. Indicators can overlap. No trim applied, no raw cells/header names."};
    for row in csv.records() {
        let row = row.map_err(|_| "Malformed/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * cols.len() > 1_000_000 {
            return Err("Row/cell limit exceeded".into());
        }
        for c in &mut r.columns {
            let s = row.get(c.index - 1).ok_or("Missing column")?;
            if s.len() > 128 * 1024 {
                return Err("Cell limit exceeded".into());
            }
            let t = s.trim();
            if s.is_empty() {
                c.empty += 1
            } else if t.is_empty() {
                c.whitespace_only += 1
            }
            if s.trim_start() != s {
                c.leading += 1
            }
            if s.trim_end() != s {
                c.trailing += 1
            }
            if t != s {
                c.trim_changes += 1
            }
            if s.contains('\t') {
                c.contains_tab += 1
            }
            if s.contains(['\n', '\r']) {
                c.contains_linebreak += 1
            }
        }
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

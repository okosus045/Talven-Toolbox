mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeSet, path::Path};
#[derive(Serialize, Debug)]
pub struct Column {
    pub index: usize,
    pub min: Option<usize>,
    pub max: usize,
    pub total_scalars: u64,
    pub histogram: [usize; 6],
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: Vec<Column>,
    pub bucket_labels: [&'static str; 6],
    pub notice: &'static str,
}
fn bucket(n: usize) -> usize {
    match n {
        0 => 0,
        1..=8 => 1,
        9..=32 => 2,
        33..=128 => 3,
        129..=512 => 4,
        _ => 5,
    }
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
    let mut r=Report{rows:0,columns:cols.iter().map(|&index|Column{index,min:None,max:0,total_scalars:0,histogram:[0;6]}).collect(),bucket_labels:["0","1-8","9-32","33-128","129-512","513+"],notice:"Unicode scalar counts of parsed data cells (not bytes, grapheme clusters, terminal width or rendered pixels); header excluded, newline inside quoted field counted. No raw fields or headers."};
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * cols.len() > 1_000_000 {
            return Err("Record/cell limit exceeded".into());
        }
        for c in &mut r.columns {
            let s = row.get(c.index - 1).ok_or("Missing column")?;
            if s.len() > 128 * 1024 {
                return Err("Selected cell too large".into());
            }
            let n = s.chars().count();
            c.min = Some(c.min.map_or(n, |m| m.min(n)));
            c.max = c.max.max(n);
            c.total_scalars += n as u64;
            c.histogram[bucket(n)] += 1;
        }
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

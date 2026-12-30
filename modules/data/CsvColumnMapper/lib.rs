mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeSet, path::Path};
#[derive(Clone, Debug)]
pub struct Column {
    pub source: usize,
    pub name: String,
}
pub fn mapping(s: &str) -> Result<Column, String> {
    let (i, n) = s.split_once(':').ok_or("Use source-index:new-header")?;
    let source = i.parse().map_err(|_| "Invalid column index")?;
    if source == 0 || n.trim().is_empty() || n.len() > 256 || n.chars().any(|c| c.is_control()) {
        return Err("Invalid index/header".into());
    }
    Ok(Column {
        source,
        name: n.into(),
    })
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub source_columns: usize,
    pub output_columns: usize,
    pub rows: usize,
    pub formula_like_fields: usize,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
}
fn formula(s: &str) -> bool {
    s.starts_with(['\t', '\r', '\n'])
        || s.trim_start_matches(|c: char| {
            c.is_whitespace()
                || c.is_control()
                || matches!(c, '\u{feff}' | '\u{200b}' | '\u{200c}' | '\u{200d}')
        })
        .starts_with(['=', '+', '-', '@', '＝', '＋', '－', '＠'])
}
pub fn plan(p: &Path, cols: &[Column]) -> Result<Plan, String> {
    if cols.is_empty() || cols.len() > 256 {
        return Err("Choose 1–256 columns".into());
    }
    let mut names = BTreeSet::new();
    let mut sources = BTreeSet::new();
    for c in cols {
        if c.source == 0
            || c.name.trim().is_empty()
            || c.name.len() > 256
            || c.name.chars().any(|x| x.is_control())
            || !names.insert(c.name.to_lowercase())
            || !sources.insert(c.source)
        {
            return Err("Invalid or duplicate mapping".into());
        }
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid CSV header")?.len();
    if width == 0 || width > 256 || cols.iter().any(|c| c.source > width) {
        return Err("Mapping exceeds input header".into());
    }
    let mut writer = csv::WriterBuilder::new()
        .quote_style(csv::QuoteStyle::Always)
        .from_writer(Vec::new());
    writer
        .write_record(cols.iter().map(|x| &x.name))
        .map_err(|_| "CSV write failed")?;
    let mut r=Summary{source_columns:width,output_columns:cols.len(),rows:0,formula_like_fields:cols.iter().filter(|x|formula(&x.name)).count(),notice:"Mapping changes headers/order and drops unselected columns; cell values are preserved, including formula-like strings. Review, import as text, never assume safe spreadsheet input."};
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * cols.len() > 1_000_000 {
            return Err("Record/cell limit exceeded".into());
        }
        let mut values = vec![];
        for c in cols {
            let s = row.get(c.source - 1).ok_or("Missing source column")?;
            if s.len() > 128 * 1024 {
                return Err("Cell limit exceeded".into());
            }
            if formula(s) {
                r.formula_like_fields += 1
            }
            values.push(s)
        }
        writer
            .write_record(values)
            .map_err(|_| "CSV write failed")?;
    }
    let output = writer.into_inner().map_err(|_| "CSV write failed")?;
    if output.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(Plan { summary: r, output })
}
pub fn export(p: &Path, plan: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit mapping confirmation required".into());
    }
    fileguard::save_new(p, &plan.output)
}

mod fileguard;
mod local;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
#[derive(Serialize, Debug)]
pub struct Finding {
    pub record: usize,
    pub column: usize,
    pub scalar_index: usize,
    pub category: &'static str,
    pub codepoint: String,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub flagged_cells: usize,
    pub flagged_characters: usize,
    pub counts: BTreeMap<&'static str, usize>,
    pub findings: Vec<Finding>,
    pub truncated: bool,
    pub notice: &'static str,
}
fn kind(c: char) -> Option<&'static str> {
    match c {
        '\t' | '\r' | '\n' => Some("field_whitespace_control"),
        '\u{061c}'
        | '\u{200e}'
        | '\u{200f}'
        | '\u{202a}'..='\u{202e}'
        | '\u{2066}'..='\u{2069}' => Some("bidi_format"),
        '\u{200b}'..='\u{200d}' | '\u{2060}' | '\u{feff}' | '\u{00ad}' => {
            Some("zero_width_or_format")
        }
        '\u{00a0}' | '\u{202f}' | '\u{2000}'..='\u{200a}' | '\u{3000}' => Some("non_ascii_space"),
        _ if c.is_control() => Some("control"),
        _ => None,
    }
}
pub fn inspect(p: &Path, cols: &[usize]) -> Result<Report, String> {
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
    let mut r=Report{rows:0,flagged_cells:0,flagged_characters:0,counts:BTreeMap::new(),findings:vec![],truncated:false,notice:"Presence of selected control/format/space codepoints only; many are legitimate. One-based data record/column/scalar index. No raw cell text/header names. Not exhaustive Unicode security detection."};
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.rows += 1;
        if r.rows > 50_000 || r.rows * cols.len() > 1_000_000 {
            return Err("Row/cell limit exceeded".into());
        }
        for &col in cols {
            let s = row.get(col - 1).ok_or("Missing column")?;
            if s.len() > 128 * 1024 {
                return Err("Cell limit exceeded".into());
            }
            let mut hit = false;
            for (i, c) in s.chars().enumerate() {
                if let Some(category) = kind(c) {
                    hit = true;
                    r.flagged_characters += 1;
                    *r.counts.entry(category).or_insert(0) += 1;
                    if r.findings.len() < 20_000 {
                        r.findings.push(Finding {
                            record: r.rows,
                            column: col,
                            scalar_index: i + 1,
                            category,
                            codepoint: format!("U+{:04X}", c as u32),
                        })
                    } else {
                        r.truncated = true
                    }
                }
            }
            if hit {
                r.flagged_cells += 1
            }
        }
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

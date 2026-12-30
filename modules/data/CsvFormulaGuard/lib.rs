mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Finding {
    pub record: usize,
    pub column: usize,
    pub category: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub records: usize,
    pub cells: usize,
    pub flagged: usize,
    pub findings: Vec<Finding>,
    pub truncated: bool,
    pub notice: &'static str,
}
pub struct Review {
    pub report: Report,
    output: Vec<u8>,
}
fn risk(s: &str) -> Option<&'static str> {
    if s.starts_with(['\t', '\r', '\n']) {
        return Some("leading_control");
    }
    let trimmed = s.trim_start_matches(|c: char| {
        c.is_whitespace()
            || c.is_control()
            || matches!(c, '\u{feff}' | '\u{200b}' | '\u{200c}' | '\u{200d}')
    });
    if trimmed.starts_with(['=', '+', '-', '@', '＝', '＋', '－', '＠']) {
        return Some("formula_like_prefix");
    }
    None
}
pub fn inspect(p: &Path, delimiter: u8) -> Result<Review, String> {
    if !matches!(delimiter, b',' | b';' | b'\t') {
        return Err("Choose comma, semicolon or tab delimiter".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(false)
        .delimiter(delimiter)
        .from_reader(text.as_bytes());
    let mut w = csv::WriterBuilder::new()
        .delimiter(delimiter)
        .quote_style(csv::QuoteStyle::Always)
        .from_writer(Vec::new());
    let mut r=Report{records:0,cells:0,flagged:0,findings:vec![],truncated:false,notice:"Heuristic spreadsheet formula-prefix risk only. Apostrophe-prefixed output changes parsed cell content; spreadsheet behavior varies. No guarantee; import as text and review before opening."};
    for row in csv.records() {
        let row = row.map_err(|_| "CSV parse or width error")?;
        r.records += 1;
        if r.records > 50_000 || row.len() > 256 {
            return Err("CSV record/column limit exceeded".into());
        }
        let mut safe = vec![];
        for (i, s) in row.iter().enumerate() {
            r.cells += 1;
            if r.cells > 1_000_000 || s.len() > 128 * 1024 {
                return Err("Cell/count limit exceeded".into());
            }
            if let Some(category) = risk(s) {
                r.flagged += 1;
                if r.findings.len() < 20_000 {
                    r.findings.push(Finding {
                        record: r.records,
                        column: i + 1,
                        category,
                    })
                } else {
                    r.truncated = true
                }
                safe.push(format!("'{s}"))
            } else {
                safe.push(s.to_owned())
            }
        }
        w.write_record(safe).map_err(|_| "CSV output failed")?;
    }
    let output = w.into_inner().map_err(|_| "CSV output failed")?;
    if output.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(Review { report: r, output })
}
pub fn save_report(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}
pub fn export(p: &Path, r: &Review, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit review confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}
pub fn delimiter(s: &str) -> Result<u8, String> {
    match s {
        "comma" => Ok(b','),
        "semicolon" => Ok(b';'),
        "tab" => Ok(b'\t'),
        _ => Err("Choose comma, semicolon or tab".into()),
    }
}

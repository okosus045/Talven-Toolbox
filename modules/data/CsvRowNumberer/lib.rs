mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Clone, Debug)]
pub struct Options {
    pub header: String,
    pub start: u64,
    pub step: u64,
    pub front: bool,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub rows: usize,
    pub columns: usize,
    pub first: Option<u64>,
    pub last: Option<u64>,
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
pub fn plan(p: &Path, o: &Options) -> Result<Plan, String> {
    if o.header.trim().is_empty()
        || o.header.len() > 256
        || o.header.chars().any(|c| c.is_control())
        || o.step == 0
    {
        return Err("Invalid index header or step".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let h = csv.headers().map_err(|_| "Invalid CSV header")?.clone();
    if h.len() > 255
        || h.iter()
            .any(|s| s.to_lowercase() == o.header.to_lowercase())
    {
        return Err("Header conflict or column limit".into());
    }
    let mut w = csv::WriterBuilder::new()
        .quote_style(csv::QuoteStyle::Always)
        .from_writer(Vec::new());
    let mut headers = h.iter().map(str::to_owned).collect::<Vec<_>>();
    if o.front {
        headers.insert(0, o.header.clone())
    } else {
        headers.push(o.header.clone())
    }
    w.write_record(&headers).map_err(|_| "CSV write failed")?;
    let mut r=Summary{rows:0,columns:headers.len(),first:None,last:None,formula_like_fields:headers.iter().filter(|s|formula(s)).count(),notice:"One index per parsed CSV data record, including quoted multiline fields. Values retained including formula-like strings; import as text. New copy only."};
    for row in csv.records() {
        let row = row.map_err(|_| "Inconsistent CSV record")?;
        if r.rows >= 50_000
            || (r.rows + 1) * headers.len() > 1_000_000
            || row.iter().any(|s| s.len() > 128 * 1024)
        {
            return Err("CSV size limits exceeded".into());
        }
        let n = (r.rows as u64)
            .checked_mul(o.step)
            .and_then(|v| o.start.checked_add(v))
            .ok_or("Index overflow")?;
        r.first.get_or_insert(n);
        r.last = Some(n);
        r.rows += 1;
        r.formula_like_fields += row.iter().filter(|s| formula(s)).count();
        let num = n.to_string();
        let mut vals = row.iter().collect::<Vec<_>>();
        if o.front {
            vals.insert(0, &num)
        } else {
            vals.push(&num)
        }
        w.write_record(vals).map_err(|_| "CSV write failed")?;
    }
    let output = w.into_inner().map_err(|_| "CSV write failed")?;
    if output.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(Plan { summary: r, output })
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit numbering confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}

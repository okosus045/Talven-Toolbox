mod fileguard;
mod local;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{collections::BTreeSet, path::Path};
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: Vec<usize>,
    pub include_header: bool,
    pub sha256: String,
    pub notice: &'static str,
}
fn field(h: &mut Sha256, s: &str) {
    h.update((s.len() as u64).to_be_bytes());
    h.update(s.as_bytes())
}
pub fn checksum(p: &Path, cols: &[usize], header: bool) -> Result<Report, String> {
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
    let hd = csv.headers().map_err(|_| "Invalid CSV header")?.clone();
    if hd.len() > 256 || cols.iter().any(|&i| i > hd.len()) {
        return Err("Column outside header or width limit".into());
    }
    let mut h = Sha256::new();
    h.update(b"CsvColumnChecksum-v1\0");
    h.update((cols.len() as u64).to_be_bytes());
    for &c in cols {
        h.update((c as u64).to_be_bytes())
    }
    h.update([header as u8]);
    if header {
        for &c in cols {
            field(&mut h, hd.get(c - 1).unwrap())
        }
    }
    let mut rows = 0;
    for row in csv.records() {
        let row = row.map_err(|_| "Inconsistent CSV record")?;
        rows += 1;
        if rows > 50_000 || rows * cols.len() > 1_000_000 {
            return Err("Record/cell limit exceeded".into());
        }
        h.update([0x52]);
        for &c in cols {
            let s = row.get(c - 1).ok_or("Missing column")?;
            if s.len() > 128 * 1024 {
                return Err("Selected cell too large".into());
            }
            field(&mut h, s);
        }
    }
    h.update([0x45]);
    h.update((rows as u64).to_be_bytes());
    Ok(Report{rows,columns:cols.to_vec(),include_header:header,sha256:format!("{:x}",h.finalize()),notice:"Digest identifies ordered parsed selected cells, not raw CSV bytes, publisher or safety. No raw fields output; fingerprint may be sensitive."})
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

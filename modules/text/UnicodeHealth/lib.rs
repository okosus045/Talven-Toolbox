use serde::Serialize;
use std::{
    collections::BTreeMap,
    fs,
    io::{Read, Write},
    path::Path,
};
use unicode_general_category::{get_general_category, GeneralCategory as Cat};
use unicode_normalization::UnicodeNormalization;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Finding {
    pub line: usize,
    pub column: usize,
    pub byte_offset: usize,
    pub codepoint: String,
    pub category: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub bytes: usize,
    pub scalars: usize,
    pub lines: usize,
    pub nfc: bool,
    pub nfd: bool,
    pub nfkc: bool,
    pub nfkd: bool,
    pub counts: BTreeMap<String, usize>,
    pub findings: Vec<Finding>,
    pub truncated: bool,
    pub note: &'static str,
}
pub fn read(p: &Path) -> Result<String> {
    let m = fs::symlink_metadata(p)?;
    if m.file_type().is_symlink() || !m.is_file() || m.len() > 4 * 1024 * 1024 {
        return Err("Select regular UTF-8 file up to 4 MiB".into());
    }
    let mut b = vec![];
    fs::File::open(p)?
        .take(4 * 1024 * 1024 + 1)
        .read_to_end(&mut b)?;
    if b.len() > 4 * 1024 * 1024 {
        return Err("File size limit".into());
    }
    Ok(String::from_utf8(b)?)
}
fn flag(c: char) -> Option<&'static str> {
    if matches!(c,'\u{061c}'|'\u{200e}'|'\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
    {
        return Some("bidi-control");
    }
    if matches!(c,'\u{fe00}'..='\u{fe0f}'|'\u{e0100}'..='\u{e01ef}') {
        return Some("variation-selector");
    }
    if c.is_whitespace() && !matches!(c, ' ' | '\n' | '\r' | '\t') {
        return Some("nonstandard-whitespace");
    }
    match get_general_category(c) {
        Cat::Format => Some("format-control"),
        Cat::Control if !matches!(c, '\n' | '\r' | '\t') => Some("control"),
        Cat::NonspacingMark | Cat::SpacingMark | Cat::EnclosingMark => Some("combining-mark"),
        Cat::PrivateUse => Some("private-use"),
        Cat::Unassigned => Some("unassigned"),
        _ => None,
    }
}
pub fn analyze(s: &str) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Text limit 4 MiB".into());
    }
    let (mut line, mut col, mut n) = (1, 1, 0);
    let (mut counts, mut findings) = (BTreeMap::new(), vec![]);
    let mut truncated = false;
    for (byte, c) in s.char_indices() {
        n += 1;
        if let Some(category) = flag(c) {
            *counts.entry(category.into()).or_insert(0) += 1;
            if findings.len() < 10000 {
                findings.push(Finding {
                    line,
                    column: col,
                    byte_offset: byte,
                    codepoint: format!("U+{:04X}", c as u32),
                    category,
                })
            } else {
                truncated = true
            }
        }
        if c == '\n' {
            line += 1;
            col = 1
        } else {
            col += 1
        }
    }
    Ok(Report{bytes:s.len(),scalars:n,lines:line,nfc:s.nfc().eq(s.chars()),nfd:s.nfd().eq(s.chars()),nfkc:s.nfkc().eq(s.chars()),nfkd:s.nfkd().eq(s.chars()),counts,findings,truncated,note:"Educational Unicode inspection. Combining/format/bidi controls may be legitimate. No confusable/spoofing certainty, grapheme or language analysis."})
}
pub fn normalize(s: &str, form: &str) -> Result<String> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Text size limit".into());
    }
    let out: String = match form {
        "nfc" => s.nfc().collect(),
        "nfd" => s.nfd().collect(),
        "nfkc" => s.nfkc().collect(),
        "nfkd" => s.nfkd().collect(),
        _ => return Err("Use nfc/nfd/nfkc/nfkd".into()),
    };
    if out.len() > 16 * 1024 * 1024 {
        return Err("Normalized text size limit".into());
    }
    Ok(out)
}
pub fn write_new(bytes: &[u8], p: &Path) -> Result<()> {
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)?;
    f.write_all(bytes)?;
    f.sync_all()?;
    Ok(())
}
pub fn save_report(r: &Report, p: &Path) -> Result<()> {
    write_new(&serde_json::to_vec_pretty(r)?, p)
}

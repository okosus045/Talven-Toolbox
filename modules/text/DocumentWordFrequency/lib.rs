mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::{char::is_combining_mark, UnicodeNormalization};
#[derive(Serialize, Debug)]
pub struct Entry {
    pub rank: usize,
    pub token: Option<String>,
    pub frequency: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub total_tokens: usize,
    pub distinct_tokens: usize,
    pub entries: Vec<Entry>,
    pub notice: &'static str,
}
pub fn inspect(p: &Path, case_sensitive: bool, reveal: bool, top: usize) -> Result<Report, String> {
    if top == 0 || top > 1000 {
        return Err("Top must be 1–1000".into());
    }
    let text = local::read(p, 4 * 1024 * 1024)?;
    let mut token = String::new();
    let mut map = BTreeMap::new();
    let mut total = 0;
    let mut flush = |token: &mut String| -> Result<(), String> {
        if token.is_empty() {
            return Ok(());
        }
        total += 1;
        if total > 200_000 {
            return Err("Token count limit exceeded".into());
        }
        let k: String = if case_sensitive {
            token.nfc().collect()
        } else {
            token.nfc().case_fold().nfc().collect()
        };
        if k.len() > 1024 || map.len() >= 100_000 && !map.contains_key(&k) {
            return Err("Token length/distinct limit exceeded".into());
        }
        *map.entry(k).or_insert(0usize) += 1;
        token.clear();
        Ok(())
    };
    for c in text.chars() {
        if c.is_alphanumeric() || !token.is_empty() && is_combining_mark(c) {
            token.push(c);
            if token.len() > 1024 {
                return Err("Token length limit exceeded".into());
            }
        } else {
            flush(&mut token)?
        }
    }
    flush(&mut token)?;
    let distinct = map.len();
    let mut out: Vec<_> = map.into_iter().collect();
    out.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    let entries = out
        .into_iter()
        .take(top)
        .enumerate()
        .map(|(i, (s, n))| Entry {
            rank: i + 1,
            token: reveal.then_some(s),
            frequency: n,
        })
        .collect();
    Ok(Report{total_tokens:total,distinct_tokens:distinct,entries,notice:"Simple Unicode alphanumeric tokens plus combining marks, NFC, optional full casefold. No linguistic segmentation/stemming. Token text opt-in; reveal can expose source words."})
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

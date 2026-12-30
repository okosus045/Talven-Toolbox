pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Debug)]
pub struct Parsed {
    pub keys: BTreeMap<String, usize>,
    pub duplicates: BTreeMap<String, Vec<usize>>,
    pub malformed_lines: Vec<usize>,
}
fn valid_key(s: &str) -> bool {
    let mut b = s.bytes();
    b.next()
        .is_some_and(|c| c.is_ascii_alphabetic() || c == b'_')
        && b.all(|c| c.is_ascii_alphanumeric() || c == b'_')
        && s.len() <= 256
}
fn quoted_ok(s: &str) -> bool {
    let Some(q) = s.chars().next().filter(|c| *c == '\'' || *c == '"') else {
        return !s.split('#').next().unwrap_or("").contains(['\'', '"']);
    };
    let mut esc = false;
    for (i, c) in s.char_indices().skip(1) {
        if esc {
            esc = false;
            continue;
        }
        if c == '\\' && q == '"' {
            esc = true;
            continue;
        }
        if c == q {
            let after = s[i + c.len_utf8()..].trim();
            return after.is_empty() || after.starts_with('#');
        }
    }
    false
}
pub fn parse(input: &str) -> Result<Parsed> {
    if input.len() > 2 * 1024 * 1024 {
        return Err("Input limit 2 MiB".into());
    }
    let input = input.trim_start_matches('\u{feff}');
    let mut keys = BTreeMap::new();
    let mut duplicates: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    let mut malformed_lines = vec![];
    for (i, line) in input.lines().enumerate() {
        if i >= 50000 {
            return Err("Line count limit".into());
        }
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') {
            continue;
        }
        let t = t.strip_prefix("export ").unwrap_or(t).trim_start();
        let Some((k, v)) = t.split_once('=') else {
            if t.contains(['\'', '"', '\\']) {
                return Err(format!("Unsupported ambiguous syntax at line {}", i + 1).into());
            }
            malformed_lines.push(i + 1);
            continue;
        };
        let k = k.trim();
        let value = v.trim_start();
        if !quoted_ok(value) || value.ends_with('\\') {
            return Err(format!(
                "Unsupported multiline or continuation syntax at line {}",
                i + 1
            )
            .into());
        }
        if !valid_key(k) {
            malformed_lines.push(i + 1);
            continue;
        }
        if let Some(first) = keys.get(k) {
            let d = duplicates.entry(k.into()).or_insert_with(|| vec![*first]);
            d.push(i + 1);
        } else {
            keys.insert(k.into(), i + 1);
        }
    }
    Ok(Parsed {
        keys,
        duplicates,
        malformed_lines,
    })
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub template_keys: usize,
    pub actual_keys: usize,
    pub missing: Vec<String>,
    pub extra: Vec<String>,
    pub template_duplicates: BTreeMap<String, Vec<usize>>,
    pub actual_duplicates: BTreeMap<String, Vec<usize>>,
    pub template_malformed_lines: Vec<usize>,
    pub actual_malformed_lines: Vec<usize>,
    pub complete: bool,
    pub note: &'static str,
}
pub fn compare(template: Parsed, actual: Parsed) -> Report {
    let a: BTreeSet<_> = template.keys.keys().collect();
    let b: BTreeSet<_> = actual.keys.keys().collect();
    let missing = a.difference(&b).map(|k| (**k).clone()).collect::<Vec<_>>();
    let extra = b.difference(&a).map(|k| (**k).clone()).collect::<Vec<_>>();
    let complete = template.duplicates.is_empty()
        && actual.duplicates.is_empty()
        && template.malformed_lines.is_empty()
        && actual.malformed_lines.is_empty()
        && missing.is_empty();
    Report{template_keys:a.len(),actual_keys:b.len(),missing,extra,template_duplicates:template.duplicates,actual_duplicates:actual.duplicates,template_malformed_lines:template.malformed_lines,actual_malformed_lines:actual.malformed_lines,complete,note:"Names only, no values inspected for correctness. Strict single-line .env subset, no expansion or environment access. Complete means required key names found with no malformed/duplicate rows; extra names allowed."}
}

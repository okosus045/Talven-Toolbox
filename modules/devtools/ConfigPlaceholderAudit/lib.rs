pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
fn key(s: &str) -> bool {
    let mut b = s.bytes();
    b.next()
        .is_some_and(|c| c.is_ascii_alphabetic() || c == b'_')
        && b.all(|c| c.is_ascii_alphanumeric() || c == b'_')
        && s.len() <= 256
}
#[derive(Debug)]
pub struct Keys {
    names: BTreeSet<String>,
    pub duplicate_lines: usize,
}
pub fn parse_names(s: &str) -> Result<Keys> {
    if s.len() > 1024 * 1024 {
        return Err("Key-list limit 1 MiB".into());
    }
    let mut names = BTreeSet::new();
    let mut dup = 0;
    for (i, line) in s.lines().enumerate() {
        if i >= 20000 {
            return Err("Key count limit".into());
        }
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') {
            continue;
        }
        if !key(t) {
            return Err(
                format!("Invalid key-only line {}; provide names, not values", i + 1).into(),
            );
        }
        if !names.insert(t.into()) {
            dup += 1
        }
    }
    Ok(Keys {
        names,
        duplicate_lines: dup,
    })
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub distinct_placeholders: usize,
    pub placeholder_occurrences: usize,
    pub provided_keys: usize,
    pub key_duplicate_lines: usize,
    pub missing: Vec<String>,
    pub unused: Vec<String>,
    pub repeated: BTreeMap<String, usize>,
    pub malformed_lines: Vec<usize>,
    pub note: &'static str,
}
pub fn audit(s: &str, keys: &Keys) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Template limit 4 MiB".into());
    }
    let mut names = BTreeMap::<String, usize>::new();
    let mut malformed_lines = vec![];
    let mut total = 0;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        let mut rest = line;
        while let Some((at, end)) =
            rest.as_bytes()
                .windows(2)
                .enumerate()
                .find_map(|(i, w)| match w {
                    b"${" => Some((i, "}")),
                    b"{{" => Some((i, "}}")),
                    _ => None,
                })
        {
            if total + malformed_lines.len() >= 50000 {
                return Err("Placeholder occurrence limit".into());
            }
            let tail = &rest[at + 2..];
            let Some(close) = tail.find(end) else {
                malformed_lines.push(i + 1);
                break;
            };
            let name = tail[..close].trim();
            if key(name) {
                *names.entry(name.into()).or_insert(0) += 1;
                total += 1;
                if total > 50000 {
                    return Err("Placeholder occurrence limit".into());
                }
            } else {
                malformed_lines.push(i + 1)
            }
            rest = &tail[close + end.len()..];
        }
    }
    let used: BTreeSet<_> = names.keys().cloned().collect();
    Ok(Report{distinct_placeholders:used.len(),placeholder_occurrences:total,provided_keys:keys.names.len(),key_duplicate_lines:keys.duplicate_lines,missing:used.difference(&keys.names).cloned().collect(),unused:keys.names.difference(&used).cloned().collect(),repeated:names.into_iter().filter(|(_,n)|*n>1).collect(),malformed_lines,note:"Lexical single-line ${NAME}/{{NAME}} placeholders only, no escaping/interpolation or environment access. Comments are scanned too; unsupported syntax reported by line only."})
}

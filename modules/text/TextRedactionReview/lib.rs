#![allow(dead_code)]
mod fileguard;
use regex::Regex;
use serde::Serialize;
use std::{collections::BTreeMap, io::Read, path::Path};
const MAX: usize = 2 * 1024 * 1024;
#[derive(Clone, Debug)]
pub struct Options {
    pub emails: bool,
    pub ips: bool,
    pub secret_assignments: bool,
    pub literals: Vec<String>,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            emails: true,
            ips: true,
            secret_assignments: true,
            literals: vec![],
        }
    }
}
#[derive(Debug, Serialize)]
pub struct Summary {
    pub replacements: BTreeMap<String, usize>,
    pub input_bytes: usize,
    pub output_bytes: usize,
    pub warning: &'static str,
}
pub struct Review {
    pub preview: String,
    pub summary: Summary,
}
pub fn read(p: &Path) -> Result<String, String> {
    let (mut f, m) = fileguard::open_regular(p, MAX as u64, true)?;
    let mut b = vec![];
    (&mut f)
        .take(MAX as u64 + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() > MAX || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed or too large".into());
    }
    String::from_utf8(b).map_err(|_| "UTF-8 text required".into())
}
pub fn redact(text: &str, o: &Options) -> Result<Review, String> {
    if text.len() > MAX
        || o.literals.len() > 32
        || o.literals.iter().any(|l| l.is_empty() || l.len() > 512)
    {
        return Err("Input/literal limit exceeded".into());
    }
    let mut rules = vec![];
    if o.emails {
        rules.push((
            "email",
            Regex::new(r"(?i)[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,63}").unwrap(),
        ));
    }
    if o.ips {
        rules.push((
            "ip",
            Regex::new(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b").unwrap(),
        ));
    }
    if o.secret_assignments {
        rules.push(("secret",Regex::new(r#"(?im)\b(?:password|passwd|secret|api[_-]?key|token|authorization)\s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\r\n]+)"#).unwrap()));
    }
    for literal in &o.literals {
        rules.push((
            "literal",
            Regex::new(&regex::escape(literal)).map_err(|_| "Literal pattern unsupported")?,
        ))
    }
    let mut ranges = vec![];
    for (kind, r) in rules {
        for m in r.find_iter(text) {
            if ranges.len() >= 100_000 {
                return Err("Too many candidate matches".into());
            }
            ranges.push((m.start(), m.end(), kind));
        }
    }
    ranges.sort_by_key(|x| (x.0, std::cmp::Reverse(x.1)));
    let mut merged: Vec<(usize, usize, &str)> = vec![];
    for (s, e, k) in ranges {
        if let Some(last) = merged.last_mut() {
            if s < last.1 {
                last.1 = last.1.max(e);
                if k != last.2 {
                    last.2 = "overlap"
                }
                continue;
            }
        }
        merged.push((s, e, k));
    }
    let mut result = String::new();
    let mut counts = BTreeMap::new();
    let mut pos = 0;
    for (s, e, k) in merged {
        result.push_str(&text[pos..s]);
        result.push_str("[REDACTED]");
        *counts.entry(k.to_owned()).or_insert(0) += 1;
        pos = e;
    }
    result.push_str(&text[pos..]);
    let summary=Summary{replacements:counts,input_bytes:text.len(),output_bytes:result.len(),warning:"Heuristic review only; unmatched private data may remain. Review the entire redacted text before sharing."};
    Ok(Review {
        preview: result,
        summary,
    })
}
pub fn export(path: &Path, r: &Review, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit review confirmation required".into());
    }
    fileguard::save_new(path, r.preview.as_bytes())
}

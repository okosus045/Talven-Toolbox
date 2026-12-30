pub mod common;
use regex::Regex;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use unicode_casefold::UnicodeCaseFold;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Report {
    pub definitions: usize,
    pub explicit_references: usize,
    pub distinct_reference_ids: usize,
    pub missing: BTreeMap<String, Vec<usize>>,
    pub unused: BTreeMap<String, Vec<usize>>,
    pub duplicate_definitions: BTreeMap<String, Vec<usize>>,
    pub note: &'static str,
}
fn id(s: &str) -> String {
    s.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .case_fold()
        .collect()
}
fn marker(line: &str) -> Option<(u8, usize)> {
    let spaces = line.bytes().take_while(|b| *b == b' ').count();
    if spaces > 3 {
        return None;
    }
    let b = &line.as_bytes()[spaces..];
    let m = *b.first()?;
    if !matches!(m, b'`' | b'~') {
        return None;
    }
    let n = b.iter().take_while(|&&b| b == m).count();
    if n >= 3 {
        Some((m, n))
    } else {
        None
    }
}
pub fn check(s: &str) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Markdown limit".into());
    }
    let def = Regex::new(r"^ {0,3}\[([^\[\]\r\n]{1,256})\]:\s*\S").unwrap();
    let refe = Regex::new(r"\[([^\[\]\r\n]{1,256})\]\[([^\[\]\r\n]{0,256})\]").unwrap();
    let (mut definitions, mut refs): (BTreeMap<String, Vec<usize>>, BTreeMap<String, Vec<usize>>) =
        (BTreeMap::new(), BTreeMap::new());
    let mut fence = None;
    let mut total = 0;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        if let Some((m, l)) = fence {
            if marker(line).is_some_and(|(x, n)| x == m && n >= l)
                && line
                    .trim_start()
                    .bytes()
                    .skip_while(|b| *b == m)
                    .all(|b| b.is_ascii_whitespace())
            {
                fence = None
            }
            continue;
        }
        if let Some(f) = marker(line) {
            fence = Some(f);
            continue;
        }
        if line.starts_with("    ") || line.starts_with('\t') {
            continue;
        }
        if let Some(c) = def.captures(line) {
            let v = id(&c[1]);
            if !v.is_empty() && !v.starts_with('^') {
                definitions.entry(v).or_default().push(i + 1);
                total += 1;
                if total > 50000 {
                    return Err("Reference occurrence limit".into());
                }
            }
            continue;
        }
        let (mut at, mut ticks) = (0, 0usize);
        for c in refe.captures_iter(line) {
            let m = c.get(0).unwrap();
            ticks += line[at..m.start()].bytes().filter(|b| *b == b'`').count();
            at = m.start();
            if ticks % 2 == 1
                || line[..m.start()]
                    .bytes()
                    .rev()
                    .take_while(|b| *b == b'\\')
                    .count()
                    % 2
                    == 1
            {
                continue;
            }
            let v = id(if c[2].is_empty() { &c[1] } else { &c[2] });
            if v.is_empty() || v.starts_with('^') {
                continue;
            }
            refs.entry(v).or_default().push(i + 1);
            total += 1
        }
        if total > 50000 {
            return Err("Reference occurrence limit".into());
        }
    }
    let d: BTreeSet<_> = definitions.keys().cloned().collect();
    let r: BTreeSet<_> = refs.keys().cloned().collect();
    Ok(Report{definitions:definitions.values().map(Vec::len).sum(),explicit_references:refs.values().map(Vec::len).sum(),distinct_reference_ids:r.len(),missing:r.difference(&d).map(|k|(k.clone(),refs[k].clone())).collect(),unused:d.difference(&r).map(|k|(k.clone(),definitions[k].clone())).collect(),duplicate_definitions:definitions.into_iter().filter(|(_,l)|l.len()>1).collect(),note:"Simple one-line reference definitions and explicit full/collapsed references only. Shortcut and nested labels, multiline/HTML/container syntax omitted; unused may be shortcut-used. Never fetches destinations, no URL values exported."})
}

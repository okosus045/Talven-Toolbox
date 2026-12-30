pub mod common;
use regex::Regex;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use unicode_casefold::UnicodeCaseFold;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Report {
    pub definition_count: usize,
    pub reference_count: usize,
    pub distinct_references: usize,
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
pub fn check(s: &str) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Markdown limit 4 MiB".into());
    }
    let def = Regex::new(r"^ {0,3}\[\^([^\]\r\n]{1,256})\]:").unwrap();
    let refe = Regex::new(r"\[\^([^\]\r\n]{1,256})\]").unwrap();
    let (mut definitions, mut refs): (BTreeMap<String, Vec<usize>>, BTreeMap<String, Vec<usize>>) =
        (BTreeMap::new(), BTreeMap::new());
    let mut fence = None;
    let mut total = 0;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        let t = line.trim_start();
        if t.starts_with("```") || t.starts_with("~~~") {
            let f = t.as_bytes()[0];
            if fence == Some(f) {
                fence = None
            } else if fence.is_none() {
                fence = Some(f)
            }
            continue;
        }
        if fence.is_some() || line.starts_with("    ") || line.starts_with('\t') {
            continue;
        }
        let mut scan = line;
        if let Some(c) = def.captures(line) {
            let v = id(&c[1]);
            if !v.is_empty() {
                definitions.entry(v).or_default().push(i + 1);
                total += 1
            }
            scan = &line[c.get(0).unwrap().end()..]
        }
        let mut at = 0;
        let mut ticks = 0;
        for c in refe.captures_iter(scan) {
            let m = c.get(0).unwrap();
            ticks += scan[at..m.start()].bytes().filter(|b| *b == b'`').count();
            at = m.start();
            let escaped = scan[..m.start()]
                .bytes()
                .rev()
                .take_while(|b| *b == b'\\')
                .count()
                % 2
                == 1;
            if escaped || ticks % 2 == 1 {
                continue;
            }
            let v = id(&c[1]);
            if v.is_empty() {
                continue;
            }
            refs.entry(v).or_default().push(i + 1);
            total += 1;
        }
        if total > 50000 {
            return Err("Footnote occurrence limit".into());
        }
    }
    let d: BTreeSet<_> = definitions.keys().cloned().collect();
    let r: BTreeSet<_> = refs.keys().cloned().collect();
    let missing = r
        .difference(&d)
        .map(|k| (k.clone(), refs[k].clone()))
        .collect();
    let unused = d
        .difference(&r)
        .map(|k| (k.clone(), definitions[k].clone()))
        .collect();
    let definition_count = definitions.values().map(Vec::len).sum();
    let reference_count = refs.values().map(Vec::len).sum();
    Ok(Report{definition_count,reference_count,distinct_references:r.len(),missing,unused,duplicate_definitions:definitions.into_iter().filter(|(_,v)|v.len()>1).collect(),note:"Simple Markdown footnote syntax, case-folded/space-normalized identifiers, common code fences/inline code skipped; not full CommonMark/GFM parsing. Definition and body text not exported."})
}

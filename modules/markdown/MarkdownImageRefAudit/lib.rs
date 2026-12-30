pub mod common;
use regex::Regex;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use unicode_casefold::UnicodeCaseFold;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
fn id(s: &str) -> String {
    s.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .case_fold()
        .collect()
}
pub fn analyze(s: &str, _: &str) -> Result<Value> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Input limit".into());
    }
    let def = Regex::new(r"^ {0,3}\[([^\[\]\r\n]{1,256})\]:\s*\S")?;
    let image = Regex::new(
        r"!\[([^\[\]\r\n]{0,1024})\](?:\(([^()\r\n]{0,4096})\)|\[([^\[\]\r\n]{0,256})\])",
    )?;
    let fence = Regex::new(r"^ {0,3}(`{3,}|~{3,})(.*)$")?;
    let mut active: Option<(u8, usize)> = None;
    let mut definitions = BTreeMap::new();
    let mut uses = Vec::new();
    for (i, l) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        if let Some(c) = fence.captures(l) {
            let m = c[1].as_bytes()[0];
            let n = c[1].len();
            match active {
                Some((a, b)) if a == m && n >= b && c[2].trim().is_empty() => active = None,
                None => active = Some((m, n)),
                _ => {}
            }
            continue;
        }
        if active.is_some() || l.starts_with("    ") || l.starts_with('\t') {
            continue;
        }
        if let Some(c) = def.captures(l) {
            *definitions.entry(id(&c[1])).or_insert(0usize) += 1;
            continue;
        }
        for c in image.captures_iter(l) {
            let m = c.get(0).unwrap();
            if l[..m.start()]
                .bytes()
                .rev()
                .take_while(|b| *b == b'\\')
                .count()
                % 2
                == 1
                || l[..m.start()].contains('`')
            {
                continue;
            }
            let alt = c[1].trim().is_empty();
            let r = c.get(3).map(|x| {
                id(if x.as_str().is_empty() {
                    &c[1]
                } else {
                    x.as_str()
                })
            });
            uses.push((
                i + 1,
                alt,
                r,
                c.get(2).is_some_and(|x| x.as_str().trim().is_empty()),
            ));
            if uses.len() > 50000 {
                return Err("Image occurrence limit".into());
            }
        }
    }
    let details:Vec<_>=uses.iter().map(|(line,alt,r,empty)|json!({"line":line,"empty_alt":alt,"kind":if r.is_some(){"reference"}else{"inline"},"missing_reference":r.as_ref().is_some_and(|x|!definitions.contains_key(x)),"ambiguous_reference":r.as_ref().is_some_and(|x|definitions.get(x).is_some_and(|n|*n>1)),"empty_inline_target":empty})).collect();
    Ok(
        json!({"images_recognized":uses.len(),"empty_alt_count":uses.iter().filter(|x|x.1).count(),"details":details,"note":"One-line simple inline/full/collapsed image syntax, skips fenced code and lines after backticks; not full CommonMark, HTML/shortcut/nested targets omitted. Empty alt may be intentional decorative image. Never fetches or displays targets."}),
    )
}

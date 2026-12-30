mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Heading {
    pub line: usize,
    pub level: usize,
    pub title: Option<String>,
    pub anchor_base: Option<String>,
    pub skipped_level: bool,
    pub duplicate_anchor: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub headings: Vec<Heading>,
    pub skipped_levels: usize,
    pub repeated_anchor_bases: usize,
    pub notice: &'static str,
}
fn slug(s: &str) -> String {
    let mut out = String::new();
    for c in s.to_lowercase().chars() {
        if c.is_alphanumeric() || matches!(c, '-' | '_') {
            out.push(c)
        } else if c.is_whitespace() {
            out.push('-')
        }
    }
    out
}
fn marker(line: &str) -> Option<(char, usize, &str)> {
    let indent = line.bytes().take_while(|x| *x == b' ').count();
    if indent > 3 {
        return None;
    }
    let s = &line[indent..];
    let mark = s.chars().next()?;
    if mark != '`' && mark != '~' {
        return None;
    }
    let n = s.chars().take_while(|&x| x == mark).count();
    (n >= 3).then_some((mark, n, &s[n..]))
}
fn atx(s: &str) -> Option<(usize, &str)> {
    let n = s.bytes().take_while(|x| *x == b'#').count();
    if !(1..=6).contains(&n) || !s[n..].is_empty() && !s[n..].starts_with([' ', '\t']) {
        return None;
    }
    let t = s[n..].trim();
    let stripped = t.trim_end_matches('#');
    let title =
        if stripped.len() < t.len() && (stripped.is_empty() || stripped.ends_with([' ', '\t'])) {
            stripped.trim_end()
        } else {
            t
        };
    Some((n, title))
}
pub fn inspect(p: &Path, include: bool) -> Result<Report, String> {
    let text = local::read(p, 2 * 1024 * 1024)?;
    let mut r=Report{headings:vec![],skipped_levels:0,repeated_anchor_bases:0,notice:"Top-level ATX and simple single-line Setext headings outside fenced/indented code. Anchor bases are approximate, renderer rules differ; nested block constructs and inline markup not fully parsed."};
    let mut raw = vec![];
    let mut fence: Option<(char, usize)> = None;
    let mut prev: Option<(usize, String)> = None;
    for (i, line) in text.lines().enumerate() {
        if i >= 100_000 {
            return Err("Line count exceeded".into());
        }
        if let Some((m, n, tail)) = marker(line) {
            if let Some((fm, fnn)) = fence {
                if m == fm && n >= fnn && tail.trim().is_empty() {
                    fence = None
                }
            } else if m != '`' || !tail.contains('`') {
                fence = Some((m, n))
            }
            prev = None;
            continue;
        }
        if fence.is_some() {
            continue;
        }
        let indent = line.bytes().take_while(|x| *x == b' ').count();
        if indent > 3 || line.starts_with('\t') {
            prev = None;
            continue;
        }
        let s = line[indent..].trim_end();
        if let Some((level, title)) = atx(s) {
            raw.push((i + 1, level, title.to_owned()));
            prev = None;
        } else if !s.is_empty() && (s.bytes().all(|x| x == b'=') || s.bytes().all(|x| x == b'-')) {
            if let Some((j, title)) = prev.take() {
                raw.push((j, if s.as_bytes()[0] == b'=' { 1 } else { 2 }, title));
            }
        } else if s.is_empty() || s.starts_with(['>', '-', '*', '+', '<', '|']) {
            prev = None
        } else {
            prev = Some((i + 1, s.to_owned()));
        }
        if raw.len() > 10_000 {
            return Err("Heading limit exceeded".into());
        }
    }
    let mut anchors = BTreeMap::new();
    for (_, _, t) in &raw {
        *anchors.entry(slug(t)).or_insert(0usize) += 1
    }
    let mut last = 0;
    for (line, level, title) in raw {
        let a = slug(&title);
        let skip = level > last + 1;
        let duplicate = anchors[&a] > 1;
        if skip {
            r.skipped_levels += 1
        }
        if duplicate {
            r.repeated_anchor_bases += 1
        }
        last = level;
        r.headings.push(Heading {
            line,
            level,
            title: include.then_some(title),
            anchor_base: include.then_some(a),
            skipped_level: skip,
            duplicate_anchor: duplicate,
        });
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

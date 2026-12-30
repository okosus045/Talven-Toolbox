pub mod common;
use serde::Serialize;
use std::collections::BTreeMap;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Fence {
    pub open_line: usize,
    pub close_line: Option<usize>,
    pub marker: char,
    pub length: usize,
    pub language: String,
    pub code_lines: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub fences: usize,
    pub closed: usize,
    pub unclosed: usize,
    pub unlabeled: usize,
    pub language_counts: BTreeMap<String, usize>,
    pub blocks: Vec<Fence>,
    pub note: &'static str,
}
fn marker(line: &str) -> Option<(char, usize, &str)> {
    let spaces = line.bytes().take_while(|b| *b == b' ').count();
    if spaces > 3 {
        return None;
    }
    let s = &line[spaces..];
    let m = s.chars().next()?;
    if !matches!(m, '`' | '~') {
        return None;
    }
    let n = s.chars().take_while(|c| *c == m).count();
    if n < 3 {
        return None;
    }
    Some((m, n, &s[n..]))
}
fn language(info: &str) -> String {
    let s = info.split_whitespace().next().unwrap_or("");
    if s.is_empty() {
        "<none>".into()
    } else if s.len() <= 64
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'+' | b'.' | b'#'))
    {
        s.to_ascii_lowercase()
    } else {
        "<other>".into()
    }
}
pub fn check(s: &str) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Markdown limit".into());
    }
    let mut blocks = vec![];
    let mut pending: Option<Fence> = None;
    let mut counts = BTreeMap::new();
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        if let Some(mut f) = pending.take() {
            if marker(line).is_some_and(|(m, n, tail)| {
                m == f.marker && n >= f.length && tail.trim().is_empty()
            }) {
                f.close_line = Some(i + 1);
                blocks.push(f)
            } else {
                f.code_lines += 1;
                pending = Some(f)
            }
            continue;
        }
        if let Some((m, n, info)) = marker(line) {
            if m == '`' && info.contains('`') {
                continue;
            }
            let lang = language(info);
            *counts.entry(lang.clone()).or_insert(0) += 1;
            pending = Some(Fence {
                open_line: i + 1,
                close_line: None,
                marker: m,
                length: n,
                language: lang,
                code_lines: 0,
            });
            if blocks.len() >= 10000 {
                return Err("Fence count limit".into());
            }
        }
    }
    if let Some(f) = pending {
        blocks.push(f)
    }
    let unclosed = blocks.iter().filter(|b| b.close_line.is_none()).count();
    Ok(Report{fences:blocks.len(),closed:blocks.len()-unclosed,unclosed,unlabeled:counts.get("<none>").copied().unwrap_or(0),language_counts:counts,blocks,note:"Top-level CommonMark-style fence subset (≤3 leading spaces). Close must match marker and length; no nested container/blockquote parsing or code execution. No code text exported."})
}

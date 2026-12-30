pub mod common;
use regex::RegexBuilder;
use serde::Serialize;
use std::time::{Duration, Instant};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug, Clone)]
pub struct Hit {
    pub start: usize,
    pub end: usize,
    pub line: usize,
    pub column: usize,
    pub groups: Vec<Option<[usize; 2]>>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub hits: Vec<Hit>,
    pub text_bytes: usize,
    pub match_count: usize,
    pub complete: bool,
    pub note: &'static str,
}
pub fn search(
    pattern: &str,
    text: &str,
    ignore_case: bool,
    multiline: bool,
    limit: usize,
    cancel: &impl Fn() -> bool,
) -> Result<Report> {
    if pattern.is_empty() || pattern.len() > 4096 {
        return Err("Pattern 1–4096 bytes".into());
    }
    if text.len() > 256 * 1024 {
        return Err("Text limit 256 KiB".into());
    }
    if !(1..=2000).contains(&limit) {
        return Err("Match limit 1–2000".into());
    }
    let re = RegexBuilder::new(pattern)
        .case_insensitive(ignore_case)
        .multi_line(multiline)
        .size_limit(1024 * 1024)
        .dfa_size_limit(1024 * 1024)
        .nest_limit(64)
        .build()
        .map_err(|_| "Invalid or unsupported Rust regex / complexity limit")?;
    if re.captures_len() > 64 {
        return Err("Capture group limit 64".into());
    }
    let starts: Vec<usize> = std::iter::once(0)
        .chain(text.match_indices('\n').map(|(i, _)| i + 1))
        .collect();
    let now = Instant::now();
    let mut hits = vec![];
    let mut iter = re.captures_iter(text);
    let complete = loop {
        if cancel() {
            return Err("Cancelled".into());
        }
        if now.elapsed() > Duration::from_secs(2) {
            break false;
        }
        let Some(c) = iter.next() else { break true };
        if hits.len() >= limit {
            break false;
        }
        let m = c.get(0).unwrap();
        let line = starts
            .partition_point(|v| *v <= m.start())
            .saturating_sub(1);
        let column = text[starts[line]..m.start()].chars().count() + 1;
        hits.push(Hit {
            start: m.start(),
            end: m.end(),
            line: line + 1,
            column,
            groups: (1..c.len())
                .map(|i| c.get(i).map(|m| [m.start(), m.end()]))
                .collect(),
        });
    };
    Ok(Report{match_count:hits.len(),hits,text_bytes:text.len(),complete,note:"Rust regex subset (no backreferences/lookaround), nonoverlapping matches; byte offsets and scalar columns. Partial if match/time cap reached. No raw text or pattern in report."})
}

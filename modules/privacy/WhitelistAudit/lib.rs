mod fileguard;
mod local;
use regex::RegexSetBuilder;
use serde::Serialize;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Entry {
    pub line: usize,
    pub allowed: bool,
    pub matched_pattern_lines: Vec<usize>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub patterns: usize,
    pub entries: usize,
    pub allowed: usize,
    pub denied: usize,
    pub rows: Vec<Entry>,
    pub notice: &'static str,
}
pub fn audit(patterns: &str, input: &str, glob: bool, ignore_case: bool) -> Result<Report, String> {
    if patterns.len() > 128 * 1024 || input.len() > 2 * 1024 * 1024 {
        return Err("List size limit exceeded".into());
    }
    let mut pat = vec![];
    let mut lines = vec![];
    for (i, s) in patterns.lines().enumerate() {
        if s.is_empty() {
            continue;
        }
        if pat.len() >= 256 || s.len() > 512 {
            return Err("Pattern count/length limit exceeded".into());
        }
        let expr = if glob {
            let mut out = String::new();
            for c in s.chars() {
                match c {
                    '*' => out.push_str(".*"),
                    '?' => out.push('.'),
                    _ => out.push_str(&regex::escape(&c.to_string())),
                }
            }
            out
        } else {
            regex::escape(s)
        };
        pat.push(format!("\\A(?:{expr})\\z"));
        lines.push(i + 1)
    }
    if pat.is_empty() {
        return Err("Provide at least one allowlist pattern".into());
    }
    let set = RegexSetBuilder::new(&pat)
        .case_insensitive(ignore_case)
        .size_limit(8 * 1024 * 1024)
        .build()
        .map_err(|_| "Pattern set too large")?;
    let mut r=Report{patterns:pat.len(),entries:0,allowed:0,denied:0,rows:vec![],notice:"Explicit text allowlist match only, no security enforcement or device scan. Glob * matches zero/more chars, ? one Unicode scalar; exact whole line otherwise. Patterns/inputs omitted."};
    for (i, s) in input.lines().enumerate() {
        if s.is_empty() {
            continue;
        }
        if r.entries >= 10_000 || s.len() > 1024 {
            return Err("Input row count/length limit exceeded".into());
        }
        r.entries += 1;
        let hits: Vec<usize> = set.matches(s).iter().map(|n| lines[n]).collect();
        let allowed = !hits.is_empty();
        if allowed {
            r.allowed += 1
        } else {
            r.denied += 1
        }
        r.rows.push(Entry {
            line: i + 1,
            allowed,
            matched_pattern_lines: hits,
        });
    }
    Ok(r)
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 2 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

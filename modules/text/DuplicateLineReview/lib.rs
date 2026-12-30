mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Clone, Debug)]
pub struct Options {
    pub trim: bool,
    pub ignore_case: bool,
}
#[derive(Serialize, Debug)]
pub struct Group {
    pub lines: Vec<usize>,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub lines: usize,
    pub unique_lines: usize,
    pub repeated_lines: usize,
    pub groups: Vec<Group>,
    pub notice: &'static str,
}
pub struct Review {
    pub summary: Summary,
    output: String,
}
pub fn inspect(p: &Path, o: &Options) -> Result<Review, String> {
    let text = local::read(p, 4 * 1024 * 1024)?;
    let b = text.as_bytes();
    let mut pos = 0;
    let mut lines = 0;
    let mut groups: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    let mut out = String::new();
    while pos < b.len() {
        if lines >= 100_000 {
            return Err("Line count limit exceeded".into());
        }
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\r' | b'\n') {
            pos += 1
        }
        let content = &text[start..pos];
        if content.len() > 128 * 1024 {
            return Err("Line length limit exceeded".into());
        }
        if pos < b.len() {
            if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
                pos += 2
            } else {
                pos += 1
            }
        }
        lines += 1;
        let normalized = if o.trim { content.trim() } else { content };
        let k = if o.ignore_case {
            normalized.to_lowercase()
        } else {
            normalized.to_owned()
        };
        let g = groups.entry(k).or_default();
        if g.is_empty() {
            out.push_str(&text[start..pos]);
        }
        g.push(lines);
    }
    let unique = groups.len();
    let mut repeated: Vec<_> = groups
        .into_values()
        .filter(|x| x.len() > 1)
        .map(|lines| Group { lines })
        .collect();
    repeated.sort_by_key(|g| g.lines[0]);
    Ok(Review{summary:Summary{lines,unique_lines:unique,repeated_lines:lines-unique,groups:repeated,notice:"Exact text lines by default (line ending excluded), optional trim/Unicode lowercase. Unique copy keeps first occurrence bytes/ending; removing later lines can alter content and final newline. No original updates."},output:out})
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}
pub fn export(p: &Path, r: &Review, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit unique-copy confirmation required".into());
    }
    fileguard::save_new(p, r.output.as_bytes())
}

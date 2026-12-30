mod fileguard;
mod local;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
use unicode_casefold::UnicodeCaseFold;
#[derive(Serialize, Debug)]
pub struct Entry {
    pub line: usize,
    pub name: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Change {
    pub old: Vec<Entry>,
    pub new: Vec<Entry>,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_rows: usize,
    pub new_rows: usize,
    pub added: usize,
    pub removed: usize,
    pub unchanged: usize,
    pub spelling_changed: usize,
    pub ambiguous: usize,
    pub changes: Vec<Change>,
    pub notice: &'static str,
}
type Group = BTreeMap<String, Vec<(usize, String)>>;
fn parse(s: &str, fold: bool) -> Result<Group, String> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("List exceeds size limit".into());
    }
    let mut m = Group::new();
    let mut n = 0;
    for (i, line) in s.lines().enumerate() {
        if line.is_empty() {
            continue;
        }
        n += 1;
        if n > 20_000 || line.len() > 1024 {
            return Err("List row/name limit exceeded".into());
        }
        let key = if fold {
            line.case_fold().collect()
        } else {
            line.into()
        };
        m.entry(key).or_default().push((i + 1, line.into()));
    }
    Ok(m)
}
fn entries(xs: &[(usize, String)], names: bool) -> Vec<Entry> {
    xs.iter()
        .map(|(line, name)| Entry {
            line: *line,
            name: names.then(|| {
                name.chars()
                    .map(|c| {
                        if c.is_control()
                            || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                        {
                            '�'
                        } else {
                            c
                        }
                    })
                    .collect()
            }),
        })
        .collect()
}
pub fn compare(old: &str, new: &str, fold: bool, names: bool) -> Result<Report, String> {
    let a = parse(old, fold)?;
    let b = parse(new, fold)?;
    let mut r=Report{old_rows:a.values().map(Vec::len).sum(),new_rows:b.values().map(Vec::len).sum(),added:0,removed:0,unchanged:0,spelling_changed:0,ambiguous:0,changes:vec![],notice:"Manual name lists only. Duplicated/equivalent rows in a list are ambiguous, not silently deduplicated. No actual file operations."};
    let keys: BTreeSet<_> = a.keys().chain(b.keys()).collect();
    for k in keys {
        let x = a.get(k).map(Vec::as_slice).unwrap_or(&[]);
        let y = b.get(k).map(Vec::as_slice).unwrap_or(&[]);
        let kind = if x.len() > 1 || y.len() > 1 {
            r.ambiguous += 1;
            "ambiguous"
        } else if x.is_empty() {
            r.added += 1;
            "added"
        } else if y.is_empty() {
            r.removed += 1;
            "removed"
        } else if x[0].1 != y[0].1 {
            r.spelling_changed += 1;
            "spelling_changed"
        } else {
            r.unchanged += 1;
            continue;
        };
        r.changes.push(Change {
            old: entries(x, names),
            new: entries(y, names),
            kind,
        })
    }
    Ok(r)
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 2 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

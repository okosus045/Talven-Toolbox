mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::UnicodeNormalization;
#[derive(Clone, Copy, Debug)]
pub enum Mode {
    Exact,
    CaseFold,
    Nfc,
    NfcFold,
    WindowsLike,
}
impl Mode {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s {
            "exact" => Ok(Self::Exact),
            "casefold" => Ok(Self::CaseFold),
            "nfc" => Ok(Self::Nfc),
            "nfc-fold" => Ok(Self::NfcFold),
            "windows-like" => Ok(Self::WindowsLike),
            _ => Err("Unknown comparison mode".into()),
        }
    }
}
#[derive(Serialize, Debug)]
pub struct Entry {
    pub line: usize,
    pub name: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Group {
    pub entries: Vec<Entry>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub groups: Vec<Group>,
    pub colliding_rows: usize,
    pub notice: &'static str,
}
fn key(s: &str, m: Mode) -> String {
    match m {
        Mode::Exact => s.into(),
        Mode::CaseFold => s.case_fold().collect(),
        Mode::Nfc => s.nfc().collect(),
        Mode::NfcFold => s.nfc().case_fold().nfc().collect(),
        Mode::WindowsLike => s
            .split(['/', '\\'])
            .map(|p| {
                p.trim_end_matches(['.', ' '])
                    .nfc()
                    .case_fold()
                    .nfc()
                    .collect::<String>()
            })
            .collect::<Vec<_>>()
            .join("/"),
    }
}
pub fn inspect(text: &str, m: Mode, names: bool) -> Result<Report, String> {
    if text.len() > 2 * 1024 * 1024 {
        return Err("Input limit exceeded".into());
    }
    let mut groups: BTreeMap<String, Vec<Entry>> = BTreeMap::new();
    let mut rows = 0;
    for (i, line) in text.lines().enumerate() {
        if line.is_empty() {
            continue;
        }
        rows += 1;
        if rows > 20_000 || line.len() > 1024 {
            return Err("List size limit exceeded".into());
        }
        groups.entry(key(line, m)).or_default().push(Entry {
            line: i + 1,
            name: names.then(|| {
                line.chars()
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
        });
    }
    let mut groups: Vec<_> = groups
        .into_values()
        .filter(|v| v.len() > 1)
        .map(|entries| Group { entries })
        .collect();
    groups.sort_by_key(|g| g.entries[0].line);
    let colliding_rows = groups.iter().map(|g| g.entries.len()).sum();
    Ok(Report{rows,groups,colliding_rows,notice:"Hypothetical string equivalence only; real filesystem behavior, locale and per-directory policies vary. No filesystem reads or renames."})
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 2 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub type Ini = BTreeMap<String, BTreeMap<String, String>>;
fn name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 256
        && s.chars()
            .all(|c| !c.is_control() && !matches!(c, '[' | ']' | '=' | ':' | ';' | '#'))
}
pub fn parse(s: &str) -> Result<Ini> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("INI limit 2 MiB".into());
    }
    let mut doc = Ini::new();
    let mut section = String::new();
    let mut seen = BTreeSet::new();
    for (i, line) in s.trim_start_matches('\u{feff}').lines().enumerate() {
        if i >= 50000 {
            return Err("Line count limit".into());
        }
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') || t.starts_with(';') {
            continue;
        }
        if let Some(sec) = t.strip_prefix('[').and_then(|v| v.strip_suffix(']')) {
            let sec = sec.trim();
            if !name(sec) || !seen.insert(sec.to_owned()) {
                return Err(format!("Invalid or duplicate section at line {}", i + 1).into());
            }
            section = sec.into();
            doc.entry(section.clone()).or_default();
            continue;
        }
        let (k, v) = line
            .split_once('=')
            .ok_or_else(|| format!("Expected key=value at line {}", i + 1))?;
        let k = k.trim();
        if !name(k) || v.contains('\0') || v.ends_with('\\') {
            return Err(
                format!("Invalid key or unsupported continuation at line {}", i + 1).into(),
            );
        }
        let sec = doc.entry(section.clone()).or_default();
        if sec.insert(k.into(), v.into()).is_some() {
            return Err(format!("Duplicate key at line {}", i + 1).into());
        }
    }
    Ok(doc)
}
#[derive(Serialize, Debug)]
pub struct Conflict {
    pub section: String,
    pub key: String,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub left_sections: usize,
    pub right_sections: usize,
    pub left_only_keys: usize,
    pub right_only_keys: usize,
    pub identical_keys: usize,
    pub conflicts: Vec<Conflict>,
    pub note: &'static str,
}
pub fn preview(a: &Ini, b: &Ini) -> Report {
    let (mut left_only_keys, mut right_only_keys, mut identical_keys) = (0, 0, 0);
    let mut conflicts = vec![];
    for (s, sec) in a {
        for (k, v) in sec {
            match b.get(s).and_then(|x| x.get(k)) {
                None => left_only_keys += 1,
                Some(w) if v == w => identical_keys += 1,
                Some(_) => conflicts.push(Conflict {
                    section: s.clone(),
                    key: k.clone(),
                }),
            }
        }
    }
    for (s, sec) in b {
        for k in sec.keys() {
            if !a.get(s).is_some_and(|x| x.contains_key(k)) {
                right_only_keys += 1
            }
        }
    }
    Report{left_sections:a.len(),right_sections:b.len(),left_only_keys,right_only_keys,identical_keys,conflicts,note:"Literal strict INI subset, exact case-sensitive names/values. Preview has conflict names only. Merge outputs sorted sections/keys, preserves value text after =, omits comments/spacing. No variable expansion."}
}
pub fn merge(a: &Ini, b: &Ini, policy: &str) -> Result<String> {
    if !matches!(policy, "error" | "left" | "right") {
        return Err("Use error/left/right conflict policy".into());
    }
    if policy == "error" && !preview(a, b).conflicts.is_empty() {
        return Err("Conflicts present: explicitly choose left or right".into());
    }
    let mut out = a.clone();
    for (s, sec) in b {
        let dst = out.entry(s.clone()).or_default();
        for (k, v) in sec {
            if policy == "left" {
                dst.entry(k.clone()).or_insert_with(|| v.clone());
            } else {
                dst.insert(k.clone(), v.clone());
            }
        }
    }
    let mut text = String::new();
    for (s, sec) in out {
        if !s.is_empty() {
            text.push_str(&format!("[{s}]\n"));
        }
        for (k, v) in sec {
            text.push_str(&format!("{k}={v}\n"));
        }
        text.push('\n')
    }
    if text.len() > 4 * 1024 * 1024 {
        return Err("Merged output limit".into());
    }
    Ok(text)
}

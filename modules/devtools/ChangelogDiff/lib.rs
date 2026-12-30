pub mod common;
use regex::Regex;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Debug, Clone)]
pub struct Version {
    pub heading: String,
    pub line: usize,
    pub entries: BTreeSet<String>,
}
#[derive(Serialize, Debug)]
pub struct Diff {
    pub old: String,
    pub new: String,
    pub added_count: usize,
    pub removed_count: usize,
    pub unchanged_count: usize,
    pub added: Vec<String>,
    pub removed: Vec<String>,
}
pub fn parse(s: &str) -> Result<Vec<Version>> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Input limit 4 MiB".into());
    }
    let heading = Regex::new(r"^##\s+(?:\[([^\]]+)\]|([^\s]+))(?:\s.*)?$").unwrap();
    let bullet = Regex::new(r"^\s*[-*+]\s+(.+)$").unwrap();
    let mut versions: Vec<Version> = vec![];
    let mut seen = BTreeSet::new();
    let mut category = String::new();
    let mut fence = None;
    let mut n = 0;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line limit".into());
        }
        let t = line.trim_start();
        if t.starts_with("```") || t.starts_with("~~~") {
            let k = t.as_bytes()[0];
            if fence == Some(k) {
                fence = None
            } else if fence.is_none() {
                fence = Some(k)
            }
            continue;
        }
        if fence.is_some() {
            continue;
        }
        if let Some(c) = heading.captures(line) {
            let v = c.get(1).or_else(|| c.get(2)).unwrap().as_str().trim();
            if v.len() > 128 || v.is_empty() {
                return Err("Invalid version heading".into());
            }
            if !seen.insert(v.to_string()) {
                return Err("Duplicate version heading".into());
            }
            versions.push(Version {
                heading: v.into(),
                line: i + 1,
                entries: BTreeSet::new(),
            });
            category.clear();
            continue;
        }
        if let Some(v) = versions.last_mut() {
            if let Some(h) = line.strip_prefix("### ") {
                category = h.trim().to_owned();
                continue;
            }
            if let Some(c) = bullet.captures(line) {
                let entry = c[1].trim();
                if entry.len() > 8192 || category.len() > 512 {
                    return Err("Entry limit".into());
                }
                let key = if category.is_empty() {
                    entry.into()
                } else {
                    format!("{category}: {entry}")
                };
                v.entries.insert(key);
                n += 1;
                if n > 50000 {
                    return Err("Entry count limit".into());
                }
            }
        }
    }
    if versions.is_empty() {
        return Err("No ## version headings found".into());
    }
    Ok(versions)
}
pub fn compare(v: &[Version], old: &str, new: &str, include: bool) -> Result<Diff> {
    if old == new {
        return Err("Choose distinct versions".into());
    }
    let map: BTreeMap<_, _> = v.iter().map(|v| (v.heading.as_str(), &v.entries)).collect();
    let a = map.get(old).ok_or("Old version not found")?;
    let b = map.get(new).ok_or("New version not found")?;
    let ac = b.difference(a);
    let rc = a.difference(b);
    let added_count = ac.clone().count();
    let removed_count = rc.clone().count();
    Ok(Diff {
        old: old.into(),
        new: new.into(),
        added_count,
        removed_count,
        unchanged_count: a.intersection(b).count(),
        added: if include {
            ac.cloned().collect()
        } else {
            vec![]
        },
        removed: if include {
            rc.cloned().collect()
        } else {
            vec![]
        },
    })
}

pub mod common;
use semver::Version;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub type Versions = BTreeMap<String, Version>;
fn name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 256
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.' | b'/' | b'@'))
}
pub fn parse(s: &str) -> Result<Versions> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("List limit".into());
    }
    let mut m = BTreeMap::new();
    for (i, line) in s.lines().enumerate() {
        if i >= 20000 {
            return Err("Line count limit".into());
        }
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') {
            continue;
        }
        let (k, v) = t
            .split_once('=')
            .ok_or_else(|| format!("Expected name=version at line {}", i + 1))?;
        let (k, v) = (k.trim(), v.trim());
        if !name(k) || v.len() > 256 {
            return Err(format!("Invalid entry at line {}", i + 1).into());
        }
        let version = Version::parse(v).map_err(|_| format!("Invalid SemVer at line {}", i + 1))?;
        if m.insert(k.into(), version).is_some() {
            return Err(format!("Duplicate package at line {}", i + 1).into());
        }
    }
    Ok(m)
}
#[derive(Serialize, Debug)]
pub struct Change {
    pub name: String,
    pub old: Option<String>,
    pub new: Option<String>,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_count: usize,
    pub new_count: usize,
    pub added: usize,
    pub removed: usize,
    pub upgraded: usize,
    pub downgraded: usize,
    pub metadata_only: usize,
    pub unchanged: usize,
    pub changes: Option<Vec<Change>>,
    pub note: &'static str,
}
pub fn compare(a: &Versions, b: &Versions, details: bool) -> Report {
    use std::cmp::Ordering;
    let keys: BTreeSet<_> = a.keys().chain(b.keys()).collect();
    let (mut added, mut removed, mut upgraded, mut downgraded, mut metadata, mut unchanged) =
        (0, 0, 0, 0, 0, 0);
    let mut changes = vec![];
    for k in keys {
        let (x, y) = (a.get(k), b.get(k));
        let kind = match (x, y) {
            (None, Some(_)) => {
                added += 1;
                "added"
            }
            (Some(_), None) => {
                removed += 1;
                "removed"
            }
            (Some(x), Some(y)) => match y.cmp_precedence(x) {
                Ordering::Greater => {
                    upgraded += 1;
                    "upgraded"
                }
                Ordering::Less => {
                    downgraded += 1;
                    "downgraded"
                }
                Ordering::Equal if x != y => {
                    metadata += 1;
                    "build-metadata-only"
                }
                Ordering::Equal => {
                    unchanged += 1;
                    continue;
                }
            },
            _ => unreachable!(),
        };
        if details {
            changes.push(Change {
                name: k.clone(),
                old: x.map(ToString::to_string),
                new: y.map(ToString::to_string),
                kind,
            })
        }
    }
    Report{old_count:a.len(),new_count:b.len(),added,removed,upgraded,downgraded,metadata_only:metadata,unchanged,changes:if details{Some(changes)}else{None},note:"Manual exact name sets and SemVer precedence only; no install, registry, dependency solver, security, compatibility or advice on downgrades."}
}

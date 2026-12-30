#![allow(dead_code)]
mod fileguard;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    io::Read,
    path::Path,
};
const MAX: u64 = 4 * 1024 * 1024;
fn read(p: &Path) -> Result<String, String> {
    let (mut f, m) = fileguard::open_regular(p, MAX, true)?;
    let mut b = vec![];
    (&mut f)
        .take(MAX + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() as u64 > MAX || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed or too large".into());
    }
    String::from_utf8(b).map_err(|_| "UTF-8 manifest required".into())
}
fn name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 1024
        && !s.contains(['\\', ':', '\0'])
        && !s.starts_with('/')
        && s.split('/').all(|c| {
            !c.is_empty()
                && c != "."
                && c != ".."
                && !c.chars().any(|x| {
                    x.is_control() || matches!(x,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                })
        })
}
fn digest(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|c| c.is_ascii_hexdigit())
}
fn parse(s: &str) -> Result<BTreeMap<String, String>, String> {
    let mut m = BTreeMap::new();
    let mut seen = BTreeSet::new();
    let mut insert = |n: &str, h: &str| -> Result<(), String> {
        if !name(n) || !digest(h) || !seen.insert(n.to_lowercase()) || m.len() >= 25_000 {
            return Err("Invalid, ambiguous, or excessive manifest rows".into());
        }
        m.insert(n.into(), h.to_ascii_lowercase());
        Ok(())
    };
    if s.trim_start().starts_with('{') {
        // Custom serde visitor rejects duplicate JSON keys rather than silently retaining the last.
        use serde::de::{Deserializer, MapAccess, Visitor};
        struct V;
        impl<'de> Visitor<'de> for V {
            type Value = Vec<(String, String)>;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("object mapping file names to hashes")
            }
            fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Self::Value, M::Error> {
                let mut out = vec![];
                while let Some(v) = map.next_entry::<String, String>()? {
                    if out.len() >= 25000 {
                        return Err(serde::de::Error::custom("entry limit"));
                    }
                    out.push(v)
                }
                Ok(out)
            }
        }
        let mut d = serde_json::Deserializer::from_str(s);
        let rows = d.deserialize_map(V).map_err(|_| "Invalid JSON manifest")?;
        d.end().map_err(|_| "Trailing JSON data")?;
        for (n, h) in rows {
            insert(&n, &h)?;
        }
    } else {
        for l in s.lines().filter(|l| !l.trim().is_empty()) {
            let (h, n) = l
                .split_once("  ")
                .or_else(|| l.split_once(" *"))
                .ok_or("Malformed SHA256SUMS row")?;
            insert(n, h)?;
        }
    }
    Ok(m)
}
#[derive(Serialize, Debug)]
pub struct Diff {
    pub unchanged: usize,
    pub added: usize,
    pub removed: usize,
    pub changed: usize,
    pub names_included: bool,
    pub records: Vec<Row>,
}
#[derive(Serialize, Debug)]
pub struct Row {
    pub name: String,
    pub change: &'static str,
}
pub fn compare(a: &Path, b: &Path, include_names: bool) -> Result<Diff, String> {
    let a = parse(&read(a)?)?;
    let b = parse(&read(b)?)?;
    let mut d = Diff {
        unchanged: 0,
        added: 0,
        removed: 0,
        changed: 0,
        names_included: include_names,
        records: vec![],
    };
    let all: BTreeSet<_> = a.keys().chain(b.keys()).collect();
    for n in all {
        let change = match (a.get(n), b.get(n)) {
            (Some(x), Some(y)) if x == y => {
                d.unchanged += 1;
                continue;
            }
            (Some(_), Some(_)) => {
                d.changed += 1;
                "changed"
            }
            (Some(_), None) => {
                d.removed += 1;
                "removed"
            }
            (None, Some(_)) => {
                d.added += 1;
                "added"
            }
            _ => unreachable!(),
        };
        if include_names {
            d.records.push(Row {
                name: n.clone(),
                change,
            });
        }
    }
    Ok(d)
}
pub fn report(path: &Path, d: &Diff) -> Result<(), String> {
    fileguard::save_new(
        path,
        &serde_json::to_vec_pretty(d).map_err(|_| "JSON error")?,
    )
}

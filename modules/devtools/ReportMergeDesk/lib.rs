mod fileguard;
mod local;
use serde::{
    de::{Deserializer, MapAccess, Visitor},
    Serialize,
};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::{Path, PathBuf},
};
struct Obj;
impl<'de> Visitor<'de> for Obj {
    type Value = BTreeMap<String, Value>;
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        f.write_str("JSON object")
    }
    fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Self::Value, M::Error> {
        let mut out = BTreeMap::new();
        while let Some((k, v)) = map.next_entry::<String, Value>()? {
            if out.len() >= 10_000 || out.insert(k, v).is_some() {
                return Err(serde::de::Error::custom("duplicate/excess keys"));
            }
        }
        Ok(out)
    }
}
#[derive(Serialize, Debug)]
pub struct Conflict {
    pub key: Option<String>,
    pub sources: Vec<usize>,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub reports: usize,
    pub unique_keys: usize,
    pub identical_duplicates: usize,
    pub conflicts: Vec<Conflict>,
    pub output_keys: usize,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    merged: BTreeMap<String, Value>,
}
pub fn plan(paths: &[PathBuf], names: bool) -> Result<Plan, String> {
    if paths.len() < 2 || paths.len() > 16 {
        return Err("Select 2–16 JSON object reports".into());
    }
    let mut read_paths = BTreeSet::new();
    let mut merged = BTreeMap::new();
    let mut sources: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    let mut conflicts = BTreeSet::new();
    let mut identical = 0;
    for (i, p) in paths.iter().enumerate() {
        let text = local::read(p, 1024 * 1024)?;
        let canonical = p.canonicalize().map_err(|_| "Path unavailable")?;
        if !read_paths.insert(canonical) {
            return Err("Same source selected twice".into());
        }
        let mut d = serde_json::Deserializer::from_str(&text);
        let obj = d
            .deserialize_map(Obj)
            .map_err(|_| format!("Invalid object or duplicate key in report {}", i + 1))?;
        d.end().map_err(|_| "Trailing JSON data")?;
        for (k, v) in obj {
            if k.len() > 1024 || sources.len() >= 40_000 && !sources.contains_key(&k) {
                return Err("Key limit exceeded".into());
            }
            let row = sources.entry(k.clone()).or_default();
            row.push(i + 1);
            if conflicts.contains(&k) {
                continue;
            }
            match merged.get(&k) {
                None => {
                    merged.insert(k, v);
                }
                Some(old) if old == &v => identical += 1,
                Some(_) => {
                    merged.remove(&k);
                    conflicts.insert(k);
                }
            }
        }
    }
    let conflicts = conflicts
        .into_iter()
        .map(|k| Conflict {
            key: names.then(|| {
                k.chars()
                    .map(|c| if c.is_control() { '�' } else { c })
                    .collect()
            }),
            sources: sources[&k].clone(),
        })
        .collect();
    let r=Summary{reports:paths.len(),unique_keys:sources.len(),identical_duplicates:identical,conflicts,output_keys:merged.len(),notice:"Top-level merge; conflicting keys excluded only with explicit permission. Values may be sensitive. No raw values in preview. Nested duplicate keys use JSON parser semantics; not schema validation."};
    Ok(Plan { summary: r, merged })
}
pub fn export(p: &Path, r: &Plan, confirm: bool, omit: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit merge confirmation required".into());
    }
    if !r.summary.conflicts.is_empty() && !omit {
        return Err("Conflict resolution required: explicit omit-conflicts only".into());
    }
    let b = serde_json::to_vec_pretty(&r.merged).map_err(|_| "JSON write failed")?;
    if b.len() > 32 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    fileguard::save_new(p, &b)
}

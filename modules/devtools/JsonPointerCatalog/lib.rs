mod fileguard;
mod local;
mod strict;
use serde::Serialize;
use serde_json::Value;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Entry {
    pub pointer: String,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub type_counts: BTreeMap<&'static str, usize>,
    pub paths_included: bool,
    pub paths: Vec<Entry>,
    pub omitted_paths: usize,
    pub notice: &'static str,
}
fn walk(v: &Value, p: &mut Vec<String>, r: &mut Report, budget: &mut usize) {
    let kind = match v {
        Value::Null => "null",
        Value::Bool(_) => "boolean",
        Value::Number(_) => "number",
        Value::String(_) => "string",
        Value::Array(_) => "array",
        Value::Object(_) => "object",
    };
    r.nodes += 1;
    *r.type_counts.entry(kind).or_insert(0) += 1;
    if r.paths_included {
        let n = p.iter().map(|s| s.len() + 1).sum::<usize>();
        if n <= 2048 && *budget >= n && r.paths.len() < 20_000 {
            let pointer = if p.is_empty() {
                String::new()
            } else {
                format!("/{}", p.join("/"))
            };
            *budget -= n;
            r.paths.push(Entry { pointer, kind });
        } else {
            r.omitted_paths += 1
        }
    }
    match v {
        Value::Object(o) => {
            for (k, v) in o {
                p.push(k.replace('~', "~0").replace('/', "~1"));
                walk(v, p, r, budget);
                p.pop();
            }
        }
        Value::Array(a) => {
            for (i, v) in a.iter().enumerate() {
                p.push(i.to_string());
                walk(v, p, r, budget);
                p.pop();
            }
        }
        _ => {}
    }
}
pub fn inspect(path: &Path, include: bool) -> Result<Report, String> {
    let text = local::read(path, 2 * 1024 * 1024)?;
    let check = strict::scan_text(&text)?;
    if check.duplicate_count > 0 {
        return Err("Duplicate decoded keys; ambiguous JSON pointers".into());
    }
    let v: Value = serde_json::from_str(&text).map_err(|_| "Invalid JSON")?;
    let mut r=Report{nodes:0,type_counts:BTreeMap::new(),paths_included:include,paths:vec![],omitted_paths:0,notice:"RFC6901-style JSON pointers (empty root, ~0/~1 escaping, array indices); no scalar values. Keys may themselves be private. Long/excess paths omitted rather than truncated."};
    walk(&v, &mut vec![], &mut r, &mut (8 * 1024 * 1024));
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

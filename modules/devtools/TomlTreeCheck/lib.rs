mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Node {
    pub path: Vec<String>,
    pub kind: &'static str,
    pub children: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub type_counts: BTreeMap<&'static str, usize>,
    pub paths_included: bool,
    pub tree: Vec<Node>,
    pub notice: &'static str,
}
fn visit(
    v: &toml::Value,
    path: &mut Vec<String>,
    r: &mut Report,
    depth: usize,
) -> Result<(), String> {
    if depth > 64 || r.nodes >= 20_000 {
        return Err("TOML depth/node limit exceeded".into());
    }
    let (kind, n) = match v {
        toml::Value::String(_) => ("string", 0),
        toml::Value::Integer(_) => ("integer", 0),
        toml::Value::Float(_) => ("float", 0),
        toml::Value::Boolean(_) => ("boolean", 0),
        toml::Value::Datetime(_) => ("datetime", 0),
        toml::Value::Array(a) => ("array", a.len()),
        toml::Value::Table(t) => ("table", t.len()),
    };
    r.nodes += 1;
    *r.type_counts.entry(kind).or_insert(0) += 1;
    if r.paths_included {
        r.tree.push(Node {
            path: path.clone(),
            kind,
            children: n,
        })
    }
    match v {
        toml::Value::Table(t) => {
            for (k, val) in t {
                if k.len() > 1024 {
                    return Err("Key length exceeds limit".into());
                }
                path.push(
                    k.chars()
                        .map(|c| {
                            if c.is_control()
                                || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                            {
                                '�'
                            } else {
                                c
                            }
                        })
                        .collect(),
                );
                visit(val, path, r, depth + 1)?;
                path.pop();
            }
        }
        toml::Value::Array(a) => {
            for (i, val) in a.iter().enumerate() {
                path.push(format!("[{i}]"));
                visit(val, path, r, depth + 1)?;
                path.pop();
            }
        }
        _ => {}
    }
    Ok(())
}
pub fn inspect(p: &Path, paths: bool) -> Result<Report, String> {
    let text = local::read(p, 1024 * 1024)?;
    let v: toml::Value =
        toml::from_str(&text).map_err(|_| "Invalid TOML syntax; details omitted for privacy")?;
    let mut r=Report{nodes:0,type_counts:BTreeMap::new(),paths_included:paths,tree:vec![],notice:"TOML syntax and structural types only. No scalar values read into report; key names may themselves be private."};
    visit(&v, &mut vec![], &mut r, 0)?;
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

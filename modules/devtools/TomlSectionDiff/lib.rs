pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use toml::Value;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
fn typ(v: &Value) -> &'static str {
    match v {
        Value::String(_) => "string",
        Value::Integer(_) => "integer",
        Value::Float(_) => "float",
        Value::Boolean(_) => "boolean",
        Value::Datetime(_) => "datetime",
        Value::Array(_) => "array",
        Value::Table(_) => "table",
    }
}
pub fn parse(s: &str) -> Result<Value> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("TOML limit 4 MiB".into());
    }
    Ok(toml::from_str(s).map_err(|_| "Invalid TOML or duplicate definitions")?)
}
fn flatten<'a>(
    v: &'a Value,
    path: &mut Vec<String>,
    map: &mut BTreeMap<Vec<String>, &'a Value>,
    depth: usize,
    n: &mut usize,
    budget: &mut usize,
) -> Result<()> {
    if depth > 64 {
        return Err("TOML depth limit".into());
    }
    *n += 1;
    if *n > 100000 {
        return Err("TOML node limit".into());
    }
    if !path.is_empty() {
        *budget = budget.saturating_add(path.iter().map(|s| s.len() + 24).sum::<usize>() + 64);
        if *budget > 16 * 1024 * 1024 {
            return Err("Flattened key path budget exceeded".into());
        }
        map.insert(path.clone(), v);
    }
    if let Value::Table(t) = v {
        for (k, v) in t {
            if k.len() > 1024 {
                return Err("Key length limit".into());
            }
            path.push(k.clone());
            flatten(v, path, map, depth + 1, n, budget)?;
            path.pop();
        }
    } else if let Value::Array(a) = v {
        for x in a {
            bound_nested(x, depth + 1, n)?
        }
    }
    Ok(())
}
fn bound_nested(v: &Value, d: usize, n: &mut usize) -> Result<()> {
    if d > 64 {
        return Err("TOML depth limit".into());
    }
    *n += 1;
    if *n > 100000 {
        return Err("TOML node limit".into());
    }
    match v {
        Value::Array(a) => {
            for x in a {
                bound_nested(x, d + 1, n)?
            }
        }
        Value::Table(t) => {
            for x in t.values() {
                bound_nested(x, d + 1, n)?
            }
        }
        _ => {}
    }
    Ok(())
}
fn eq(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Float(x), Value::Float(y)) => x.to_bits() == y.to_bits(),
        (Value::Array(x), Value::Array(y)) => {
            x.len() == y.len() && x.iter().zip(y).all(|(a, b)| eq(a, b))
        }
        (Value::Table(x), Value::Table(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| eq(v, w)))
        }
        _ => a == b,
    }
}
#[derive(Serialize, Debug)]
pub struct Change {
    pub path: Vec<String>,
    pub kind: &'static str,
    pub old_type: Option<&'static str>,
    pub new_type: Option<&'static str>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_paths: usize,
    pub new_paths: usize,
    pub old_sections: usize,
    pub new_sections: usize,
    pub added: usize,
    pub removed: usize,
    pub type_changed: usize,
    pub value_changed: usize,
    pub unchanged: usize,
    pub details: Option<Vec<Change>>,
    pub note: &'static str,
}
pub fn compare(a: &Value, b: &Value, details: bool) -> Result<Report> {
    let (mut x, mut y) = (BTreeMap::new(), BTreeMap::new());
    flatten(a, &mut vec![], &mut x, 0, &mut 0, &mut 0)?;
    flatten(b, &mut vec![], &mut y, 0, &mut 0, &mut 0)?;
    let keys: BTreeSet<_> = x.keys().chain(y.keys()).collect();
    let (mut added, mut removed, mut type_changed, mut value_changed, mut unchanged) =
        (0, 0, 0, 0, 0);
    let mut changes = vec![];
    for k in keys {
        let (a, b) = (x.get(k).copied(), y.get(k).copied());
        let kind = match (a, b) {
            (None, Some(_)) => {
                added += 1;
                "added"
            }
            (Some(_), None) => {
                removed += 1;
                "removed"
            }
            (Some(a), Some(b)) if typ(a) != typ(b) => {
                type_changed += 1;
                "type-changed"
            }
            (Some(Value::Table(_)), Some(Value::Table(_))) => {
                unchanged += 1;
                continue;
            }
            (Some(a), Some(b)) if !eq(a, b) => {
                value_changed += 1;
                "value-changed"
            }
            (Some(_), Some(_)) => {
                unchanged += 1;
                continue;
            }
            _ => unreachable!(),
        };
        if details {
            changes.push(Change {
                path: k.clone(),
                kind,
                old_type: a.map(typ),
                new_type: b.map(typ),
            })
        }
    }
    Ok(Report{old_paths:x.len(),new_paths:y.len(),old_sections:x.values().filter(|v|v.is_table()).count(),new_sections:y.values().filter(|v|v.is_table()).count(),added,removed,type_changed,value_changed,unchanged,details:if details{Some(changes)}else{None},note:"Table nodes and leaf paths counted separately; tables unchanged at node if both remain tables, children compared individually; arrays compared as a whole; floats compare parsed f64 bits. No values exported."})
}

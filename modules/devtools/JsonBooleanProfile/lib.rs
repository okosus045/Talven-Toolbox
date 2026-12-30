mod fileguard;
mod local;
mod strict;
use serde::Serialize;
use serde_json::Value;
use std::{collections::BTreeMap, path::Path};
#[derive(Clone, Debug, Serialize, PartialEq, Eq, PartialOrd, Ord)]
#[serde(tag = "kind", content = "key")]
pub enum Segment {
    ObjectKey(String),
    ArrayItem,
}
#[derive(Default, Serialize, Debug)]
pub struct Counts {
    pub true_count: usize,
    pub false_count: usize,
    pub null_count: usize,
    pub other_count: usize,
}
#[derive(Serialize, Debug)]
pub struct Group {
    pub index: usize,
    pub path: Option<Vec<Segment>>,
    pub counts: Counts,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub true_count: usize,
    pub false_count: usize,
    pub null_count: usize,
    pub groups: Vec<Group>,
    pub omitted_paths: usize,
    pub notice: &'static str,
}
fn walk(
    v: &Value,
    p: &mut Vec<Segment>,
    m: &mut BTreeMap<Vec<Segment>, Counts>,
    budget: &mut usize,
) -> Result<(), String> {
    if !m.contains_key(p) {
        let bytes = p
            .iter()
            .map(|x| match x {
                Segment::ObjectKey(k) => k.len() + 32,
                Segment::ArrayItem => 32,
            })
            .sum::<usize>();
        if m.len() >= 25_000 || bytes > *budget {
            return Err("Field path group limit exceeded".into());
        }
        *budget -= bytes;
    }
    let c = m.entry(p.clone()).or_default();
    match v {
        Value::Bool(true) => c.true_count += 1,
        Value::Bool(false) => c.false_count += 1,
        Value::Null => c.null_count += 1,
        _ => c.other_count += 1,
    }
    match v {
        Value::Object(o) => {
            for (k, v) in o {
                p.push(Segment::ObjectKey(k.clone()));
                walk(v, p, m, budget)?;
                p.pop();
            }
        }
        Value::Array(a) => {
            for v in a {
                p.push(Segment::ArrayItem);
                walk(v, p, m, budget)?;
                p.pop();
            }
        }
        _ => {}
    }
    Ok(())
}
pub fn inspect(p: &Path, paths: bool) -> Result<Report, String> {
    let text = local::read(p, 2 * 1024 * 1024)?;
    let check = strict::scan_text(&text)?;
    if check.duplicate_count > 0 {
        return Err("Duplicate decoded keys; ambiguous structure".into());
    }
    let v: Value = serde_json::from_str(&text).map_err(|_| "Invalid JSON")?;
    let mut m = BTreeMap::new();
    walk(&v, &mut vec![], &mut m, &mut (16 * 1024 * 1024))?;
    let mut r=Report{nodes:check.nodes,true_count:0,false_count:0,null_count:0,groups:vec![],omitted_paths:0,notice:"Aggregate true/false/null counts grouped by structured field path; array indices collapsed to ArrayItem, distinct from object keys. Other count at same path includes other types. Missing fields are not null. Key names opt-in."};
    let mut budget = 8 * 1024 * 1024;
    for (path, c) in m {
        if c.true_count + c.false_count + c.null_count == 0 {
            continue;
        }
        r.true_count += c.true_count;
        r.false_count += c.false_count;
        r.null_count += c.null_count;
        let size = path
            .iter()
            .map(|x| match x {
                Segment::ObjectKey(k) => k.len() + 1,
                Segment::ArrayItem => 1,
            })
            .sum::<usize>();
        let path = if paths && size <= 1024 && budget >= size {
            budget -= size;
            Some(path)
        } else {
            if paths {
                r.omitted_paths += 1
            }
            None
        };
        r.groups.push(Group {
            index: r.groups.len() + 1,
            path,
            counts: c,
        });
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

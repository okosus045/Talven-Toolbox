mod fileguard;
mod local;
use serde::Serialize;
use serde_json::Value;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Fault {
    pub line: usize,
    pub category: &'static str,
    pub column: Option<usize>,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub lines: usize,
    pub valid: usize,
    pub invalid: usize,
    pub blank: usize,
    pub type_counts: BTreeMap<&'static str, usize>,
    pub faults: Vec<Fault>,
    pub fault_details_truncated: bool,
    pub notice: &'static str,
}
pub fn validate(p: &Path, strict_blank: bool, object_only: bool) -> Result<Summary, String> {
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut r=Summary{lines:0,valid:0,invalid:0,blank:0,type_counts:BTreeMap::new(),faults:vec![],fault_details_truncated:false,notice:"JSON syntax/type only. No raw fields/values, duplicate keys not detected, no schema semantics."};
    for (i, l) in text.lines().enumerate() {
        r.lines += 1;
        if r.lines > 100_000 {
            return Err("Line count exceeds limit".into());
        }
        let bad = if l.trim().is_empty() {
            r.blank += 1;
            if strict_blank {
                Some(("blank_line", None))
            } else {
                continue;
            }
        } else if l.len() > 256 * 1024 {
            Some(("line_size_limit", None))
        } else {
            match serde_json::from_str::<Value>(l) {
                Ok(v) => {
                    let kind = match v {
                        Value::Null => "null",
                        Value::Bool(_) => "boolean",
                        Value::Number(_) => "number",
                        Value::String(_) => "string",
                        Value::Array(_) => "array",
                        Value::Object(_) => "object",
                    };
                    if object_only && kind != "object" {
                        Some(("expected_object", None))
                    } else {
                        r.valid += 1;
                        *r.type_counts.entry(kind).or_insert(0) += 1;
                        None
                    }
                }
                Err(e) => Some((
                    match e.classify() {
                        serde_json::error::Category::Eof => "incomplete_json",
                        serde_json::error::Category::Syntax => "syntax",
                        serde_json::error::Category::Data => "data",
                        serde_json::error::Category::Io => "io",
                    },
                    Some(e.column()),
                )),
            }
        };
        if let Some((category, column)) = bad {
            r.invalid += 1;
            if r.faults.len() < 10_000 {
                r.faults.push(Fault {
                    line: i + 1,
                    category,
                    column,
                })
            } else {
                r.fault_details_truncated = true
            }
        }
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}

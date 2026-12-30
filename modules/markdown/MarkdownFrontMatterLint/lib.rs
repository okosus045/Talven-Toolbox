pub mod common;
use serde::Serialize;
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Issue {
    pub line: Option<usize>,
    pub key: Option<String>,
    pub code: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub has_front_matter: bool,
    pub key_count: usize,
    pub valid: bool,
    pub issues: Vec<Issue>,
    pub note: &'static str,
}
fn key(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 128
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}
fn scalar(s: &str) -> Result<Value> {
    let s = s.trim();
    if s.is_empty() {
        return Ok(Value::Null);
    }
    if matches!(
        s.chars().next(),
        Some('&' | '*' | '!' | '|' | '>' | '{' | '@' | '`')
    ) {
        return Err("Unsupported YAML syntax".into());
    }
    if s.starts_with('[') {
        let v: Value =
            serde_json::from_str(s).map_err(|_| "Only JSON-style scalar arrays supported")?;
        let a = v.as_array().ok_or("Array expected")?;
        if a.len() > 1000
            || a.iter()
                .any(|v| matches!(v, Value::Object(_) | Value::Array(_)))
        {
            return Err("Nested value unsupported".into());
        }
        return Ok(v);
    }
    if s.starts_with('"') {
        return serde_json::from_str::<String>(s)
            .map(Value::String)
            .map_err(|_| "Invalid JSON-style quoted string".into());
    }
    if s.starts_with('\'') {
        let x = s
            .strip_prefix('\'')
            .and_then(|s| s.strip_suffix('\''))
            .ok_or("Unclosed quoted string")?;
        let mut c = x.chars().peekable();
        let mut out = String::new();
        while let Some(v) = c.next() {
            if v == '\'' && c.next() != Some('\'') {
                return Err("Invalid quoted scalar".into());
            }
            out.push(v)
        }
        return Ok(Value::String(out));
    }
    if s.contains(": ")
        || s.contains(" #")
        || s.contains(['\'', '"'])
        || s.starts_with('-') && s.as_bytes().get(1) == Some(&b' ')
    {
        return Err("Unsupported nested or inline-comment syntax".into());
    }
    if matches!(s, "true" | "false" | "null") {
        return Ok(serde_json::from_str(s)?);
    }
    if let Ok(n) = serde_json::from_str::<serde_json::Number>(s) {
        return Ok(Value::Number(n));
    }
    Ok(Value::String(s.into()))
}
fn valid_date(s: &str) -> bool {
    let b = s.as_bytes();
    if b.len() != 10
        || b[4] != b'-'
        || b[7] != b'-'
        || b.iter()
            .enumerate()
            .any(|(i, c)| i != 4 && i != 7 && !c.is_ascii_digit())
    {
        return false;
    }
    let y = s[0..4].parse::<u32>().unwrap();
    let m = s[5..7].parse::<usize>().unwrap();
    let d = s[8..].parse::<u32>().unwrap();
    let leap = y % 4 == 0 && (y % 100 != 0 || y % 400 == 0);
    let days = [
        31,
        if leap { 29 } else { 28 },
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    y > 0 && (1..=12).contains(&m) && d > 0 && d <= days[m - 1]
}
fn issue(line: Option<usize>, key: Option<&str>, code: &'static str) -> Issue {
    Issue {
        line,
        key: key.map(str::to_owned),
        code,
    }
}
pub fn lint(s: &str, required: &[String]) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 || required.len() > 100 || required.iter().any(|k| !key(k)) {
        return Err("Text/required key limit or invalid key".into());
    }
    let mut lines = s.trim_start_matches('\u{feff}').lines();
    let has = lines.next() == Some("---");
    let note="Strict flat YAML-like subset; no YAML tags, anchors, aliases, block/nested values, inline comments, or arbitrary evaluation. Reports omit metadata values.";
    if !has {
        return Ok(Report {
            has_front_matter: false,
            key_count: 0,
            valid: false,
            issues: vec![issue(Some(1), None, "missing-opening-delimiter")],
            note,
        });
    }
    let mut vals = BTreeMap::new();
    let mut seen = BTreeSet::new();
    let mut issues = vec![];
    let mut closed = false;
    let mut bytes = 0;
    for (i, line) in lines.enumerate() {
        let n = i + 2;
        if n > 2000 {
            return Err("Front matter line limit".into());
        }
        bytes += line.len();
        if bytes > 128 * 1024 {
            return Err("Front matter byte limit".into());
        }
        if line == "---" {
            closed = true;
            break;
        }
        if line.trim().is_empty() || line.trim_start().starts_with('#') {
            continue;
        }
        if line.starts_with(char::is_whitespace) {
            issues.push(issue(Some(n), None, "nested-or-indented-syntax"));
            continue;
        }
        let Some((k, v)) = line.split_once(':') else {
            issues.push(issue(Some(n), None, "expected-key-colon-value"));
            continue;
        };
        let k = k.trim_end();
        if !key(k) {
            issues.push(issue(Some(n), None, "invalid-key"));
            continue;
        }
        if !seen.insert(k.to_owned()) {
            issues.push(issue(Some(n), Some(k), "duplicate-key"));
            continue;
        }
        match scalar(v) {
            Ok(v) => {
                let good = match k {
                    "title" => v.as_str().is_some_and(|s| !s.trim().is_empty()),
                    "date" => v.as_str().is_some_and(valid_date),
                    "draft" => v.is_boolean(),
                    "tags" => v.as_array().is_some_and(|a| a.iter().all(Value::is_string)),
                    _ => true,
                };
                if !good {
                    issues.push(issue(Some(n), Some(k), "invalid-common-field-type-or-date"))
                }
                vals.insert(k.to_owned(), v);
            }
            Err(_) => issues.push(issue(Some(n), Some(k), "unsupported-or-invalid-value")),
        }
    }
    if !closed {
        issues.push(issue(None, None, "missing-closing-delimiter"))
    }
    for k in required {
        if !vals.contains_key(k) {
            issues.push(issue(None, Some(k), "required-key-missing-or-invalid"))
        }
    }
    Ok(Report {
        has_front_matter: true,
        key_count: seen.len(),
        valid: issues.is_empty(),
        issues,
        note,
    })
}

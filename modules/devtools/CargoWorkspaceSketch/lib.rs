pub mod common;
use serde_json::{json, Value};
use std::collections::BTreeSet;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub fn analyze(s: &str, option: &str) -> Result<Value> {
    if s.len() > 1024 * 1024 {
        return Err("Input limit".into());
    }
    let resolver = if option.is_empty() { "2" } else { option };
    if !matches!(resolver, "1" | "2" | "3") {
        return Err("Resolver must be 1, 2 or 3".into());
    }
    let mut members = BTreeSet::new();
    let mut folded = BTreeSet::new();
    for (i, l) in s.lines().enumerate() {
        let l = l.trim();
        if l.is_empty() {
            continue;
        }
        if l.len() > 256
            || l.split('/').any(|p| {
                p.is_empty()
                    || p == "."
                    || p == ".."
                    || p.starts_with('.')
                    || p.ends_with('.')
                    || !p
                        .bytes()
                        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.'))
                    || matches!(
                        p.split('.').next().unwrap().to_ascii_uppercase().as_str(),
                        "CON"
                            | "PRN"
                            | "AUX"
                            | "NUL"
                            | "COM1"
                            | "COM2"
                            | "COM3"
                            | "COM4"
                            | "COM5"
                            | "COM6"
                            | "COM7"
                            | "COM8"
                            | "COM9"
                            | "LPT1"
                            | "LPT2"
                            | "LPT3"
                            | "LPT4"
                            | "LPT5"
                            | "LPT6"
                            | "LPT7"
                            | "LPT8"
                            | "LPT9"
                    )
            })
        {
            return Err(format!("Invalid relative literal member on line {}", i + 1).into());
        }
        if !folded.insert(l.to_ascii_lowercase()) || !members.insert(l.to_owned()) {
            return Err(format!("Duplicate or case collision on line {}", i + 1).into());
        }
        if members.len() > 2000 {
            return Err("Member limit".into());
        }
    }
    if members.is_empty() {
        return Err("Enter at least one member".into());
    }
    let mut nested = Vec::new();
    for m in &folded {
        let parts = m.match_indices('/');
        for (i, _) in parts {
            if folded.contains(&m[..i]) {
                nested.push(m.clone());
                break;
            }
        }
    }
    let out = format!(
        "[workspace]\nresolver = \"{resolver}\"\nmembers = [\n{}]\n",
        members
            .iter()
            .map(|m| format!("    \"{m}\",\n"))
            .collect::<String>()
    );
    Ok(
        json!({"members":members.len(),"nested_members_case_folded":nested,"workspace_toml":out,"note":"Text sketch only; no Cargo execution, no filesystem resolution, nested members require manual review."}),
    )
}

mod fileguard;
mod local;
mod strict;
use serde::Serialize;
use serde_json::Value;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Finding {
    pub number_index: usize,
    pub path: Option<Vec<String>>,
    pub flags: Vec<&'static str>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub numbers: usize,
    pub flagged: usize,
    pub counts: BTreeMap<&'static str, usize>,
    pub findings: Vec<Finding>,
    pub truncated: bool,
    pub notice: &'static str,
}
fn flags(s: &str) -> Vec<&'static str> {
    let mut r = vec![];
    if s.bytes().any(|b| matches!(b, b'.' | b'e' | b'E')) {
        r.push("decimal_or_exponent_precision_review");
        match s.parse::<f64>() {
            Ok(x) if !x.is_finite() => r.push("binary64_overflow"),
            Ok(x)
                if x == 0.
                    && s.split(['e', 'E'])
                        .next()
                        .unwrap_or("")
                        .bytes()
                        .any(|b| matches!(b, b'1'..=b'9')) =>
            {
                r.push("binary64_underflow_to_zero")
            }
            Err(_) => r.push("binary64_parse_unavailable"),
            _ => {}
        }
    } else {
        if s.parse::<i64>().is_err() {
            r.push("outside_signed_64")
        }
        if s != "-0" && (s.starts_with('-') || s.parse::<u64>().is_err()) {
            r.push("outside_unsigned_64")
        }
        let abs = s.strip_prefix('-').unwrap_or(s);
        if abs
            .parse::<u64>()
            .map(|n| n > 9_007_199_254_740_991)
            .unwrap_or(true)
        {
            r.push("outside_binary64_safe_integer")
        }
    }
    r
}
fn walk(v: &Value, path: &mut Vec<String>, include: bool, r: &mut Report) {
    match v {
        Value::Number(n) => {
            r.numbers += 1;
            let f = flags(&n.to_string());
            if !f.is_empty() {
                r.flagged += 1;
                for k in &f {
                    *r.counts.entry(k).or_insert(0) += 1
                }
                if r.findings.len() < 20_000 {
                    let p = if include {
                        Some(if path.iter().map(|x| x.len() + 1).sum::<usize>() > 1024 {
                            vec!["(path too long)".into()]
                        } else {
                            path.iter().map(|s|s.chars().take(256).map(|c|if c.is_control()||matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}'){'�'}else{c}).collect()).collect()
                        })
                    } else {
                        None
                    };
                    r.findings.push(Finding {
                        number_index: r.numbers,
                        path: p,
                        flags: f,
                    })
                } else {
                    r.truncated = true
                }
            }
        }
        Value::Object(o) => {
            for (k, v) in o {
                path.push(k.clone());
                walk(v, path, include, r);
                path.pop();
            }
        }
        Value::Array(a) => {
            for (i, v) in a.iter().enumerate() {
                path.push(format!("[{i}]"));
                walk(v, path, include, r);
                path.pop();
            }
        }
        _ => {}
    }
}
pub fn inspect(p: &Path, paths: bool) -> Result<Report, String> {
    let text = local::read(p, 2 * 1024 * 1024)?;
    let check = strict::scan_text(&text)?;
    if check.duplicate_count > 0 {
        return Err("Duplicate object keys; refusing ambiguous number audit".into());
    }
    let v: Value = serde_json::from_str(&text).map_err(|_| "Invalid JSON")?;
    let mut r=Report{nodes:check.nodes,numbers:0,flagged:0,counts:BTreeMap::new(),findings:vec![],truncated:false,notice:"Exact lexical integer range checks (signed/unsigned64, ±(2^53−1)); decimal/exponent precision review flags are conservative, not proof of actual loss. Binary64 overflow/zero underflow indicators. Values never shown; paths opt-in."};
    walk(&v, &mut vec![], paths, &mut r);
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

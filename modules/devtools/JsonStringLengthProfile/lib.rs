mod fileguard;
mod local;
mod strict;
use serde::Serialize;
use serde_json::Value;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Position {
    pub string_index: usize,
    pub length: usize,
    pub pointer: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub strings: usize,
    pub empty: usize,
    pub units: &'static str,
    pub histogram: [usize; 6],
    pub labels: [&'static str; 6],
    pub min: Option<usize>,
    pub max: Option<usize>,
    pub p50: Option<usize>,
    pub p95: Option<usize>,
    pub p99: Option<usize>,
    pub longest: Vec<Position>,
    pub notice: &'static str,
}
fn bucket(n: usize) -> usize {
    match n {
        0 => 0,
        1..=16 => 1,
        17..=64 => 2,
        65..=256 => 3,
        257..=1024 => 4,
        _ => 5,
    }
}
fn walk(
    v: &Value,
    p: &mut Vec<String>,
    bytes: bool,
    paths: bool,
    lengths: &mut Vec<usize>,
    top: &mut Vec<Position>,
) {
    match v {
        Value::String(s) => {
            let n = if bytes { s.len() } else { s.chars().count() };
            lengths.push(n);
            let idx = lengths.len();
            let qualifies = top.len() < 20 || top.last().is_some_and(|x| n > x.length);
            if qualifies {
                let pointer = if paths && p.iter().map(|x| x.len() + 1).sum::<usize>() <= 1024 {
                    Some(if p.is_empty() {
                        String::new()
                    } else {
                        format!("/{}", p.join("/"))
                    })
                } else {
                    None
                };
                top.push(Position {
                    string_index: idx,
                    length: n,
                    pointer,
                });
                top.sort_by_key(|x| (std::cmp::Reverse(x.length), x.string_index));
                top.truncate(20);
            }
        }
        Value::Object(o) => {
            for (k, v) in o {
                p.push(k.replace('~', "~0").replace('/', "~1"));
                walk(v, p, bytes, paths, lengths, top);
                p.pop();
            }
        }
        Value::Array(a) => {
            for (i, v) in a.iter().enumerate() {
                p.push(i.to_string());
                walk(v, p, bytes, paths, lengths, top);
                p.pop();
            }
        }
        _ => {}
    }
}
pub fn inspect(p: &Path, bytes: bool, paths: bool) -> Result<Report, String> {
    let text = local::read(p, 2 * 1024 * 1024)?;
    let check = strict::scan_text(&text)?;
    if check.duplicate_count > 0 {
        return Err("Duplicate decoded keys; ambiguous structure".into());
    }
    let v: Value = serde_json::from_str(&text).map_err(|_| "Invalid JSON")?;
    let mut data = vec![];
    let mut lengths = vec![];
    walk(&v, &mut vec![], bytes, paths, &mut lengths, &mut data);
    lengths.sort_unstable();
    let pct = |p: usize| {
        if lengths.is_empty() {
            None
        } else {
            Some(lengths[(lengths.len() * p).div_ceil(100).saturating_sub(1)])
        }
    };
    let mut hist = [0; 6];
    for &n in &lengths {
        hist[bucket(n)] += 1
    }
    let strings = lengths.len();
    data.sort_by_key(|x| (std::cmp::Reverse(x.length), x.string_index));
    data.truncate(20);
    Ok(Report{nodes:check.nodes,strings,empty:hist[0],units:if bytes{"utf8_bytes"}else{"unicode_scalars"},histogram:hist,labels:["0","1-16","17-64","65-256","257-1024","1025+"],min:lengths.first().copied(),max:lengths.last().copied(),p50:pct(50),p95:pct(95),p99:pct(99),longest:data,notice:"Decoded string VALUES only (keys excluded); nearest-rank percentiles. No raw values. Pointer detail opt-in and long paths omitted. Scalar count differs from grapheme/display width."})
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

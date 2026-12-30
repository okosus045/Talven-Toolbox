mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Position {
    pub line: usize,
    pub length: usize,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub lines: usize,
    pub units: &'static str,
    pub histogram: [usize; 7],
    pub labels: [&'static str; 7],
    pub min: Option<usize>,
    pub max: Option<usize>,
    pub p50: Option<usize>,
    pub p90: Option<usize>,
    pub p95: Option<usize>,
    pub p99: Option<usize>,
    pub longest: Vec<Position>,
    pub notice: &'static str,
}
fn bucket(n: usize) -> usize {
    match n {
        0 => 0,
        1..=40 => 1,
        41..=80 => 2,
        81..=120 => 3,
        121..=200 => 4,
        201..=500 => 5,
        _ => 6,
    }
}
pub fn inspect(text: &str, bytes: bool) -> Result<Summary, String> {
    if text.len() > 4 * 1024 * 1024 {
        return Err("Input limit exceeded".into());
    }
    let b = text.as_bytes();
    let mut pos = 0;
    let mut data = vec![];
    let mut hist = [0; 7];
    while pos < b.len() {
        if data.len() >= 100_000 {
            return Err("Line count exceeded".into());
        }
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\r' | b'\n') {
            pos += 1
        }
        let len = if bytes {
            pos - start
        } else {
            text[start..pos].chars().count()
        };
        hist[bucket(len)] += 1;
        data.push(Position {
            line: data.len() + 1,
            length: len,
        });
        if pos < b.len() {
            if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
                pos += 2
            } else {
                pos += 1
            }
        }
    }
    let mut lengths: Vec<_> = data.iter().map(|x| x.length).collect();
    lengths.sort_unstable();
    let pct = |p: usize| {
        if lengths.is_empty() {
            None
        } else {
            Some(lengths[(lengths.len() * p).div_ceil(100).saturating_sub(1)])
        }
    };
    let lines = data.len();
    data.sort_by_key(|x| (std::cmp::Reverse(x.length), x.line));
    data.truncate(20);
    Ok(Summary{lines,units:if bytes{"utf8_bytes"}else{"unicode_scalars"},histogram:hist,labels:["0","1-40","41-80","81-120","121-200","201-500","501+"],min:lengths.first().copied(),max:lengths.last().copied(),p50:pct(50),p90:pct(90),p95:pct(95),p99:pct(99),longest:data,notice:"Nearest-rank percentiles. CRLF/LF/CR excluded; no extra record after trailing newline. Scalar count differs from grapheme clusters/render width. No raw text."})
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 4 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}

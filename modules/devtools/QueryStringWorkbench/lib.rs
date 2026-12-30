pub mod common;
use serde::Serialize;
use std::collections::BTreeMap;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Clone, Debug, PartialEq, Eq)]
pub struct Pair {
    pub key: String,
    pub value: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub pair_count: usize,
    pub unique_key_count: usize,
    pub duplicate_key_count: usize,
    pub duplicate_pair_rows: usize,
    pub empty_keys: usize,
    pub no_value_rows: usize,
    pub pairs: Option<Vec<Pair>>,
}
fn decode(s: &str, form: bool) -> Result<String> {
    let b = s.as_bytes();
    let mut out = vec![];
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' {
            let hi = *b.get(i + 1).ok_or("Malformed percent escape")?;
            let lo = *b.get(i + 2).ok_or("Malformed percent escape")?;
            let d = |x: u8| (x as char).to_digit(16).ok_or("Malformed percent escape");
            out.push((d(hi)? * 16 + d(lo)?) as u8);
            i += 3
        } else {
            out.push(if form && b[i] == b'+' { b' ' } else { b[i] });
            i += 1
        }
    }
    Ok(String::from_utf8(out).map_err(|_| "Decoded query is not UTF-8")?)
}
pub fn parse(input: &str, form: bool) -> Result<Vec<Pair>> {
    if input.len() > 256 * 1024 {
        return Err("Query limit 256 KiB".into());
    }
    let s = input.strip_prefix('?').unwrap_or(input);
    if input.starts_with("https://") || input.starts_with("http://") {
        return Err("Supply only the query string, not a full URL".into());
    }
    if s.contains('#') {
        return Err("Query only, not URL fragment (encode literal #)".into());
    }
    if s.is_empty() {
        return Ok(vec![]);
    }
    let mut pairs = vec![];
    for piece in s.split('&') {
        let (key, value) = match piece.split_once('=') {
            Some((k, v)) => (decode(k, form)?, Some(decode(v, form)?)),
            None => (decode(piece, form)?, None),
        };
        pairs.push(Pair { key, value });
        if pairs.len() > 2000 {
            return Err("Pair count limit".into());
        }
    }
    Ok(pairs)
}
fn encode_part(s: &str, form: bool) -> String {
    let mut out = String::new();
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') {
            out.push(b as char)
        } else if form && b == b' ' {
            out.push('+')
        } else {
            out.push_str(&format!("%{b:02X}"))
        }
    }
    out
}
pub fn encode(v: &[Pair], form: bool) -> Result<String> {
    if v.len() > 2000
        || v.iter()
            .map(|p| p.key.len() + p.value.as_ref().map(String::len).unwrap_or(0))
            .sum::<usize>()
            > 256 * 1024
    {
        return Err("Pair/input limit".into());
    }
    let mut parts = vec![];
    for p in v {
        let mut s = encode_part(&p.key, form);
        if let Some(v) = &p.value {
            s.push('=');
            s.push_str(&encode_part(v, form))
        }
        parts.push(s)
    }
    let out = parts.join("&");
    if out.len() > 768 * 1024 {
        return Err("Encoded query limit".into());
    }
    if v.len() == 1 && out.is_empty() {
        return Err("Single empty key without value is indistinguishable from no pairs; use empty value (=)".into());
    }
    Ok(out)
}
pub fn report(v: &[Pair], include: bool) -> Report {
    let mut m = BTreeMap::new();
    let mut pairset = std::collections::BTreeSet::new();
    let mut duplicate_pair_rows = 0;
    for p in v {
        *m.entry(&p.key).or_insert(0usize) += 1;
        if !pairset.insert((&p.key, &p.value)) {
            duplicate_pair_rows += 1
        }
    }
    Report {
        pair_count: v.len(),
        unique_key_count: m.len(),
        duplicate_key_count: m.values().filter(|n| **n > 1).count(),
        duplicate_pair_rows,
        empty_keys: v.iter().filter(|p| p.key.is_empty()).count(),
        no_value_rows: v.iter().filter(|p| p.value.is_none()).count(),
        pairs: if include { Some(v.to_owned()) } else { None },
    }
}

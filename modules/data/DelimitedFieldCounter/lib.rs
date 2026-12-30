mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Summary {
    pub records: usize,
    pub histogram: BTreeMap<usize, usize>,
    pub expected_fields: Option<usize>,
    pub mismatched_records: Vec<usize>,
    pub mismatch_count: usize,
    pub notice: &'static str,
}
pub fn delimiter(s: &str) -> Result<u8, String> {
    match s {
        "comma" => Ok(b','),
        "semicolon" => Ok(b';'),
        "tab" => Ok(b'\t'),
        "pipe" => Ok(b'|'),
        _ => Err("Unknown delimiter".into()),
    }
}
#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Bare,
    Quoted,
    AfterQuote,
}
pub fn count(text: &str, delim: u8, expected: Option<usize>) -> Result<Summary, String> {
    if text.len() > 2 * 1024 * 1024
        || !matches!(delim, b',' | b';' | b'\t' | b'|')
        || expected.is_some_and(|x| x == 0 || x > 1024)
    {
        return Err("Invalid limits".into());
    }
    let mut r=Summary{records:0,histogram:BTreeMap::new(),expected_fields:expected,mismatched_records:vec![],mismatch_count:0,notice:"Strict delimited record grammar: quotes at field start, doubled quotes, LF/CRLF/CR; quoted newlines stay inside record. Blank record counts as one empty field. No raw fields or values."};
    let b = text.as_bytes();
    let mut i = 0;
    let mut state = State::Start;
    let mut fields = 1;
    let mut pending = false;
    fn record(r: &mut Summary, fields: usize) -> Result<(), String> {
        if r.records >= 100_000 || fields > 1024 {
            return Err("Record/field limit exceeded".into());
        }
        r.records += 1;
        *r.histogram.entry(fields).or_insert(0) += 1;
        if r.expected_fields.is_some_and(|x| x != fields) {
            r.mismatch_count += 1;
            if r.mismatched_records.len() < 20_000 {
                r.mismatched_records.push(r.records)
            }
        }
        Ok(())
    }
    while i < b.len() {
        let c = b[i];
        pending = true;
        match state {
            State::Quoted => {
                if c == b'"' {
                    if b.get(i + 1) == Some(&b'"') {
                        i += 2;
                        continue;
                    } else {
                        state = State::AfterQuote
                    }
                }
            }
            State::Start | State::Bare | State::AfterQuote => {
                if c == delim {
                    fields += 1;
                    if fields > 1024 {
                        return Err("Field limit exceeded".into());
                    }
                    state = State::Start
                } else if matches!(c, b'\r' | b'\n') {
                    record(&mut r, fields)?;
                    if c == b'\r' && b.get(i + 1) == Some(&b'\n') {
                        i += 1
                    }
                    fields = 1;
                    state = State::Start;
                    pending = false;
                } else if c == b'"' && state == State::Start {
                    state = State::Quoted
                } else if c == b'"' || state == State::AfterQuote {
                    return Err(format!("Invalid quote placement near byte {}", i + 1));
                } else {
                    state = State::Bare
                }
            }
        }
        i += 1
    }
    if state == State::Quoted {
        return Err("Unclosed quoted field".into());
    }
    if pending {
        record(&mut r, fields)?
    }
    Ok(r)
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 2 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}

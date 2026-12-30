pub mod common;
use serde::Serialize;
use std::collections::BTreeMap;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug, Clone)]
pub struct Candidate {
    pub delimiter: &'static str,
    pub logical_records: usize,
    pub min_columns: usize,
    pub max_columns: usize,
    pub modal_columns: usize,
    pub modal_records: usize,
    pub inconsistent_records: usize,
    pub quoted_fields: usize,
    pub quote_errors: usize,
    pub quoted_line_breaks: usize,
    pub lf: usize,
    pub crlf: usize,
    pub cr: usize,
    pub truncated: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub quote_mode: &'static str,
    pub candidates: Vec<Candidate>,
    pub unique_consistent_multicolumn: Option<&'static str>,
    pub note: &'static str,
}
#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Plain,
    Quoted,
    Closed,
}
fn analyze(s: &str, name: &'static str, delim: u8, quotes: bool) -> Candidate {
    let bytes = s.as_bytes();
    let (mut i, mut width, mut active, mut state) = (0, 1, false, State::Start);
    let (mut quoted_fields, mut quote_errors, mut quoted_line_breaks, mut lf, mut crlf, mut cr) =
        (0, 0, 0, 0, 0, 0);
    let mut hist: BTreeMap<usize, usize> = BTreeMap::new();
    let mut records = 0;
    let mut truncated = false;
    while i < bytes.len() {
        let b = bytes[i];
        i += 1;
        if state == State::Quoted {
            if b == b'"' {
                if bytes.get(i) == Some(&b'"') {
                    i += 1
                } else {
                    state = State::Closed
                }
            } else if b == b'\r' || b == b'\n' {
                if b == b'\r' && bytes.get(i) == Some(&b'\n') {
                    i += 1
                }
                quoted_line_breaks += 1
            }
            continue;
        }
        if b == delim {
            width += 1;
            active = true;
            state = State::Start;
        } else if b == b'\n' || b == b'\r' {
            if b == b'\r' && bytes.get(i) == Some(&b'\n') {
                i += 1;
                crlf += 1
            } else if b == b'\r' {
                cr += 1
            } else {
                lf += 1
            }
            *hist.entry(width).or_insert(0) += 1;
            records += 1;
            width = 1;
            active = false;
            state = State::Start;
            if records >= 100000 && i < bytes.len() {
                truncated = true;
                break;
            }
        } else if quotes && b == b'"' && state == State::Start {
            quoted_fields += 1;
            state = State::Quoted;
            active = true
        } else {
            if state == State::Closed || quotes && b == b'"' && state == State::Plain {
                quote_errors += 1
            }
            state = State::Plain;
            active = true
        }
    }
    if !truncated {
        if state == State::Quoted {
            quote_errors += 1
        }
        if active {
            *hist.entry(width).or_insert(0) += 1;
            records += 1
        }
    }
    let (modal_columns, modal_records) = hist
        .iter()
        .max_by_key(|(w, n)| (**n, std::cmp::Reverse(**w)))
        .map(|(w, n)| (*w, *n))
        .unwrap_or((0, 0));
    Candidate {
        delimiter: name,
        logical_records: records,
        min_columns: hist.keys().next().copied().unwrap_or(0),
        max_columns: hist.keys().next_back().copied().unwrap_or(0),
        modal_columns,
        modal_records,
        inconsistent_records: records - modal_records,
        quoted_fields,
        quote_errors,
        quoted_line_breaks,
        lf,
        crlf,
        cr,
        truncated,
    }
}
pub fn probe(s: &str, quotes: bool) -> Result<Report> {
    if s.len() > 8 * 1024 * 1024 || s.contains('\0') {
        return Err("Expected UTF-8 table up to 8 MiB without NUL".into());
    }
    let s = s.trim_start_matches('\u{feff}');
    let candidates: Vec<_> = [
        ("comma", b','),
        ("tab", b'\t'),
        ("semicolon", b';'),
        ("pipe", b'|'),
    ]
    .into_iter()
    .map(|(name, d)| analyze(s, name, d, quotes))
    .collect();
    let good: Vec<_> = candidates
        .iter()
        .filter(|c| {
            c.modal_columns > 1
                && c.inconsistent_records == 0
                && c.quote_errors == 0
                && !c.truncated
                && c.logical_records >= 2
        })
        .collect();
    let unique = if good.len() == 1 {
        Some(good[0].delimiter)
    } else {
        None
    };
    Ok(Report{quote_mode:if quotes{"double-quote"}else{"literal-no-quote"},candidates,unique_consistent_multicolumn:unique,note:"Structural diagnostics only; no inferred encoding or semantic/header validation. A unique consistent candidate is evidence, not proof of intended dialect. No cell values retained."})
}

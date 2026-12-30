#![allow(dead_code)]
mod fileguard;

use serde::Serialize;
use std::{collections::BTreeMap, io::Read, path::PathBuf};
#[derive(Serialize, Debug)]
pub struct Entry {
    pub index: usize,
    pub bytes: Option<usize>,
    pub lf: usize,
    pub crlf: usize,
    pub cr: usize,
    pub final_newline: Option<bool>,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: Vec<Entry>,
    pub histogram: BTreeMap<&'static str, usize>,
    pub files: usize,
    pub unavailable: usize,
    pub total_lf: usize,
    pub total_crlf: usize,
    pub total_cr: usize,
    pub notice: &'static str,
}
fn analyze(s: &str, index: usize) -> Entry {
    let b = s.as_bytes();
    let (mut i, mut lf, mut crlf, mut cr) = (0, 0, 0, 0);
    while i < b.len() {
        if b[i] == b'\r' && b.get(i + 1) == Some(&b'\n') {
            crlf += 1;
            i += 2
        } else if b[i] == b'\r' {
            cr += 1;
            i += 1
        } else if b[i] == b'\n' {
            lf += 1;
            i += 1
        } else {
            i += 1
        }
    }
    let types = (lf > 0) as u8 + (crlf > 0) as u8 + (cr > 0) as u8;
    Entry {
        index,
        bytes: Some(s.len()),
        lf,
        crlf,
        cr,
        final_newline: Some(b.last().is_some_and(|c| matches!(c, b'\r' | b'\n'))),
        kind: if types > 1 {
            "mixed"
        } else if lf > 0 {
            "lf"
        } else if crlf > 0 {
            "crlf"
        } else if cr > 0 {
            "cr"
        } else {
            "no_endings"
        },
    }
}
pub fn inspect(paths: &[PathBuf]) -> Result<Report, String> {
    if paths.is_empty() || paths.len() > 64 {
        return Err("Select 1–64 files".into());
    }
    let mut r=Report{rows:vec![],histogram:BTreeMap::new(),files:paths.len(),unavailable:0,total_lf:0,total_crlf:0,total_cr:0,notice:"Explicit UTF-8 files only, counts no text/path output. No file writes or normalization."};
    let mut budget = 64 * 1024 * 1024u64;
    for (i, p) in paths.iter().enumerate() {
        let row = if budget == 0 {
            Entry {
                index: i + 1,
                bytes: None,
                lf: 0,
                crlf: 0,
                cr: 0,
                final_newline: None,
                kind: "unavailable",
            }
        } else {
            match bounded_read(p, &mut budget) {
                Ok(s) => {
                    if s.contains('\0') {
                        Entry {
                            index: i + 1,
                            bytes: None,
                            lf: 0,
                            crlf: 0,
                            cr: 0,
                            final_newline: None,
                            kind: "unavailable",
                        }
                    } else {
                        analyze(&s, i + 1)
                    }
                }
                Err(_) => Entry {
                    index: i + 1,
                    bytes: None,
                    lf: 0,
                    crlf: 0,
                    cr: 0,
                    final_newline: None,
                    kind: "unavailable",
                },
            }
        };
        if row.kind == "unavailable" {
            r.unavailable += 1;
        }
        *r.histogram.entry(row.kind).or_insert(0) += 1;
        r.total_lf += row.lf;
        r.total_crlf += row.crlf;
        r.total_cr += row.cr;
        r.rows.push(row);
    }
    Ok(r)
}

fn bounded_read(p: &std::path::Path, budget: &mut u64) -> Result<String, String> {
    let limit = (*budget).min(4 * 1024 * 1024);
    let (mut f, m) = fileguard::open_regular(p, limit, true)?;
    let mut b = vec![];
    let result = (&mut f).take(limit).read_to_end(&mut b);
    *budget = budget.saturating_sub(b.len() as u64);
    result.map_err(|_| "Read error")?;
    if !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed".into());
    }
    String::from_utf8(b).map_err(|_| "UTF-8 required".into())
}

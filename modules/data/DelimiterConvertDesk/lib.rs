mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Summary {
    pub records: usize,
    pub cells: usize,
    pub output_bytes: usize,
    pub formula_like_fields: usize,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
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
    After,
}
fn formula(s: &str) -> bool {
    s.starts_with(['\t', '\r', '\n'])
        || s.trim_start_matches(|c: char| {
            c.is_whitespace()
                || c.is_control()
                || matches!(c, '\u{feff}' | '\u{200b}' | '\u{200c}' | '\u{200d}')
        })
        .starts_with(['=', '+', '-', '@', '＝', '＋', '－', '＠'])
}
fn field(out: &mut Vec<u8>, cell: &mut Vec<u8>, r: &mut Summary) -> Result<(), String> {
    if cell.len() > 128 * 1024 || r.cells >= 1_000_000 {
        return Err("Cell/count limit exceeded".into());
    }
    let s = std::str::from_utf8(cell).map_err(|_| "Invalid UTF-8 field")?;
    if formula(s) {
        r.formula_like_fields += 1
    }
    r.cells += 1;
    out.push(b'"');
    for &b in cell.iter() {
        out.push(b);
        if b == b'"' {
            out.push(b'"')
        }
    }
    out.push(b'"');
    cell.clear();
    if out.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(())
}
pub fn plan(p: &Path, from: u8, to: u8) -> Result<Plan, String> {
    if ![b',', b';', b'\t', b'|'].contains(&from) || ![b',', b';', b'\t', b'|'].contains(&to) {
        return Err("Invalid delimiters".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let b = text.as_bytes();
    let mut i = 0;
    let mut state = State::Start;
    let mut pending = false;
    let mut fields = 1;
    let mut cell = vec![];
    let mut out = vec![];
    let mut r=Summary{records:0,cells:0,output_bytes:0,formula_like_fields:0,notice:"Strict delimiter/quote grammar; every parsed field preserved, all output fields quoted, LF record separators. Quoted newlines preserved. Formula-like values retained: import as text, not guaranteed safe."};
    while i < b.len() {
        pending = true;
        let c = b[i];
        if state == State::Quoted {
            if c == b'"' {
                if b.get(i + 1) == Some(&b'"') {
                    cell.push(b'"');
                    i += 2;
                    continue;
                } else {
                    state = State::After
                }
            } else {
                cell.push(c)
            }
        } else if c == from {
            field(&mut out, &mut cell, &mut r)?;
            out.push(to);
            state = State::Start;
            fields += 1;
            if fields > 1024 {
                return Err("Field count exceeded".into());
            }
        } else if matches!(c, b'\r' | b'\n') {
            field(&mut out, &mut cell, &mut r)?;
            out.push(b'\n');
            if r.records >= 50_000 {
                return Err("Record limit exceeded".into());
            }
            r.records += 1;
            fields = 1;
            state = State::Start;
            pending = false;
            if c == b'\r' && b.get(i + 1) == Some(&b'\n') {
                i += 1
            }
        } else if c == b'"' && state == State::Start {
            state = State::Quoted
        } else if c == b'"' || state == State::After {
            return Err(format!("Invalid quote placement at byte {}", i + 1));
        } else {
            state = State::Bare;
            cell.push(c)
        }
        if cell.len() > 128 * 1024 {
            return Err("Cell exceeds limit".into());
        }
        i += 1
    }
    if state == State::Quoted {
        return Err("Unclosed quoted field".into());
    }
    if pending {
        if r.records >= 50_000 {
            return Err("Record limit exceeded".into());
        }
        field(&mut out, &mut cell, &mut r)?;
        out.push(b'\n');
        r.records += 1
    }
    if out.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    r.output_bytes = out.len();
    Ok(Plan {
        summary: r,
        output: out,
    })
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit conversion confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}

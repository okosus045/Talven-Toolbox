mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Fault {
    pub record: usize,
    pub first_line: usize,
    pub last_line: usize,
    pub fields: usize,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct GrammarFault {
    pub line: usize,
    pub byte_offset: usize,
    pub category: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub records: usize,
    pub header_fields: Option<usize>,
    pub expected_fields: Option<usize>,
    pub short_rows: usize,
    pub long_rows: usize,
    pub matched_rows: usize,
    pub faults: Vec<Fault>,
    pub grammar_fault: Option<GrammarFault>,
    pub notice: &'static str,
}
#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Bare,
    Quoted,
    After,
}
fn record(
    r: &mut Report,
    fields: usize,
    first: usize,
    last: usize,
    expected: Option<usize>,
) -> Result<(), String> {
    if r.records >= 100_000 || fields > 1024 {
        return Err("Record/field limit exceeded".into());
    }
    r.records += 1;
    if r.records == 1 {
        r.header_fields = Some(fields);
        r.expected_fields = Some(expected.unwrap_or(fields));
        return Ok(());
    }
    let e = r.expected_fields.unwrap();
    if fields == e {
        r.matched_rows += 1
    } else {
        let kind = if fields < e {
            r.short_rows += 1;
            "short"
        } else {
            r.long_rows += 1;
            "long"
        };
        if r.faults.len() < 20_000 {
            r.faults.push(Fault {
                record: r.records,
                first_line: first,
                last_line: last,
                fields,
                kind,
            });
        }
    }
    Ok(())
}
pub fn inspect(p: &Path, expected: Option<usize>) -> Result<Report, String> {
    if expected.is_some_and(|x| x == 0 || x > 1024) {
        return Err("Expected width must be 1–1024".into());
    }
    let text = local::read(p, 4 * 1024 * 1024)?;
    let b = text.as_bytes();
    let (mut i, mut line, mut first, mut fields) = (0, 1, 1, 1);
    let mut state = State::Start;
    let mut pending = false;
    let mut r=Report{records:0,header_fields:None,expected_fields:None,short_rows:0,long_rows:0,matched_rows:0,faults:vec![],grammar_fault:None,notice:"Strict comma CSV quote grammar; first record as header. Record numbers include header, physical lines include quoted multiline fields. Stops at first grammar fault; later rows unknown. No raw fields."};
    while i < b.len() {
        let c = b[i];
        pending = true;
        if state == State::Quoted {
            if c == b'"' {
                if b.get(i + 1) == Some(&b'"') {
                    i += 2;
                    continue;
                } else {
                    state = State::After
                }
            } else if c == b'\r' {
                if b.get(i + 1) == Some(&b'\n') {
                    i += 1
                }
                line += 1
            } else if c == b'\n' {
                line += 1
            }
        } else if c == b',' {
            fields += 1;
            if fields > 1024 {
                return Err("Field limit exceeded".into());
            }
            state = State::Start
        } else if matches!(c, b'\r' | b'\n') {
            record(&mut r, fields, first, line, expected)?;
            if c == b'\r' && b.get(i + 1) == Some(&b'\n') {
                i += 1
            }
            line += 1;
            first = line;
            fields = 1;
            state = State::Start;
            pending = false;
        } else if c == b'"' && state == State::Start {
            state = State::Quoted
        } else if c == b'"' || state == State::After {
            r.grammar_fault = Some(GrammarFault {
                line,
                byte_offset: i,
                category: "invalid_quote_placement",
            });
            return Ok(r);
        } else {
            state = State::Bare
        }
        i += 1;
    }
    if state == State::Quoted {
        r.grammar_fault = Some(GrammarFault {
            line,
            byte_offset: b.len(),
            category: "unclosed_quoted_field",
        });
    } else if pending {
        record(&mut r, fields, first, line, expected)?
    }
    if r.records == 0 && r.grammar_fault.is_none() {
        return Err("Empty CSV; header required".into());
    }
    Ok(r)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

pub mod common;
use serde::Serialize;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub type Rows = Vec<Vec<String>>;
fn delimiter(s: &str) -> Result<u8> {
    match s {
        "comma" => Ok(b','),
        "tab" => Ok(b'\t'),
        "semicolon" => Ok(b';'),
        "pipe" => Ok(b'|'),
        _ => Err("Choose comma/tab/semicolon/pipe".into()),
    }
}
#[derive(PartialEq, Eq)]
enum State {
    Start,
    Plain,
    Quoted,
    Closed,
}
pub fn parse(input: &str, delim: &str) -> Result<Rows> {
    if input.len() > 24 * 1024 * 1024 || input.contains('\0') {
        return Err("Input limit or NUL".into());
    }
    let d = delimiter(delim)?;
    let mut iter = input
        .strip_prefix('\u{feff}')
        .unwrap_or(input)
        .bytes()
        .peekable();
    let (mut st, mut active) = (State::Start, false);
    let (mut field, mut row, mut records) = (Vec::new(), Vec::new(), Vec::new());
    let mut cells = 0;
    fn push(f: &mut Vec<u8>, r: &mut Vec<String>, cells: &mut usize) -> Result<()> {
        if r.len() >= 1024 || *cells >= 1_000_000 || f.len() > 1024 * 1024 {
            return Err("Cell limit".into());
        }
        r.push(String::from_utf8(std::mem::take(f)).map_err(|_| "Invalid UTF-8 field")?);
        *cells += 1;
        Ok(())
    }
    while let Some(b) = iter.next() {
        if st == State::Quoted {
            if b == b'"' {
                if iter.peek() == Some(&b'"') {
                    iter.next();
                    field.push(b'"')
                } else {
                    st = State::Closed
                }
            } else {
                field.push(b)
            }
            continue;
        }
        if b == d {
            push(&mut field, &mut row, &mut cells)?;
            st = State::Start;
            active = true;
        } else if b == b'\r' || b == b'\n' {
            if b == b'\r' && iter.peek() == Some(&b'\n') {
                iter.next();
            }
            push(&mut field, &mut row, &mut cells)?;
            records.push(std::mem::take(&mut row));
            if records.len() > 100000 {
                return Err("Record limit".into());
            }
            st = State::Start;
            active = false;
        } else if st == State::Closed {
            return Err("Text after closing quote".into());
        } else if b == b'"' {
            if st != State::Start {
                return Err("Quote inside unquoted field".into());
            }
            st = State::Quoted;
            active = true
        } else {
            field.push(b);
            st = State::Plain;
            active = true
        }
    }
    if st == State::Quoted {
        return Err("Unclosed quoted field".into());
    }
    if active {
        push(&mut field, &mut row, &mut cells)?;
        records.push(row);
    }
    if records.len() > 100000 {
        return Err("Record limit".into());
    }
    Ok(records)
}
fn serialize(rows: &Rows, delim: &str, quote_all: bool, crlf: bool) -> Result<String> {
    let d = delimiter(delim)?;
    let mut out = String::new();
    for row in rows {
        if row.is_empty() {
            return Err("Zero-field row unsupported".into());
        }
        for (i, v) in row.iter().enumerate() {
            if i > 0 {
                out.push(d as char)
            }
            let q = quote_all
                || v.bytes()
                    .any(|b| b == d || matches!(b, b'"' | b'\r' | b'\n'))
                || v.is_empty() && row.len() == 1
                || out.is_empty() && v.starts_with('\u{feff}');
            if q {
                out.push('"');
                for c in v.chars() {
                    if c == '"' {
                        out.push('"')
                    }
                    out.push(c)
                }
                out.push('"')
            } else {
                out.push_str(v)
            }
        }
        out.push_str(if crlf { "\r\n" } else { "\n" });
        if out.len() > 24 * 1024 * 1024 {
            return Err("Serialized output limit".into());
        }
    }
    Ok(out)
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub cells: usize,
    pub min_columns: usize,
    pub max_columns: usize,
    pub output_bytes: usize,
    pub formula_like_cells: usize,
    pub roundtrip_equal: bool,
    pub note: &'static str,
}
pub fn roundtrip(
    input: &str,
    source: &str,
    dest: &str,
    quote_all: bool,
    crlf: bool,
) -> Result<(Report, String)> {
    if input.len() > 8 * 1024 * 1024 {
        return Err("Selected input limit 8 MiB".into());
    }
    let r = parse(input, source)?;
    let out = serialize(&r, dest, quote_all, crlf)?;
    let check = parse(&out, dest)?;
    if r != check {
        return Err("Round-trip cell equality failed; no output".into());
    }
    let formula = r
        .iter()
        .flatten()
        .filter(|v| {
            v.trim_start().starts_with(['=', '+', '-', '@']) || v.starts_with(['\t', '\r', '\n'])
        })
        .count();
    Ok((Report{rows:r.len(),cells:r.iter().map(Vec::len).sum(),min_columns:r.iter().map(Vec::len).min().unwrap_or(0),max_columns:r.iter().map(Vec::len).max().unwrap_or(0),output_bytes:out.len(),formula_like_cells:formula,roundtrip_equal:true,note:"Exact decoded cell/record equality under this parser, not byte identity or spreadsheet safety. Formula-like values retained, not sanitized; use a trusted plain-text workflow."},out))
}

use std::{
    collections::HashSet,
    fs::{File, Metadata},
    io::Read,
    path::Path,
};
pub type Result<T> = std::result::Result<T, String>;
pub const DELIMITERS: [(&str, u8); 4] = [
    ("comma", b','),
    ("tab", b'\t'),
    ("semicolon", b';'),
    ("pipe", b'|'),
];
pub const ENCODINGS: [&str; 7] = [
    "auto",
    "utf-8",
    "utf-8-sig",
    "utf-16",
    "utf-32",
    "cp1251",
    "cp1252",
];
const MAX_BYTES: u64 = 16 * 1024 * 1024;
const MAX_ROWS: usize = 100_000;
const MAX_COLS: usize = 256;
const MAX_CELLS: usize = 1_000_000;
const MAX_FIELD: usize = 4 * 131072;
#[derive(Clone, Debug)]
pub struct Table {
    pub headers: Vec<String>,
    pub rows: Vec<Vec<String>>,
    pub delimiter: String,
    pub encoding: String,
}
fn same(a: &Metadata, b: &Metadata) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        (
            a.dev(),
            a.ino(),
            a.len(),
            a.mtime(),
            a.mtime_nsec(),
            a.ctime(),
            a.ctime_nsec(),
        ) == (
            b.dev(),
            b.ino(),
            b.len(),
            b.mtime(),
            b.mtime_nsec(),
            b.ctime(),
            b.ctime_nsec(),
        )
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        (
            a.file_size(),
            a.last_write_time(),
            a.creation_time(),
            a.file_attributes(),
        ) == (
            b.file_size(),
            b.last_write_time(),
            b.creation_time(),
            b.file_attributes(),
        )
    }
    #[cfg(not(any(unix, windows)))]
    {
        a.len() == b.len() && a.modified().ok() == b.modified().ok()
    }
}
fn decode(raw: &[u8], requested: &str) -> Result<(String, String)> {
    let encoding = if requested == "auto" {
        if raw.starts_with(&[0xff, 0xfe, 0, 0]) || raw.starts_with(&[0, 0, 0xfe, 0xff]) {
            "utf-32"
        } else if raw.starts_with(&[0xff, 0xfe]) || raw.starts_with(&[0xfe, 0xff]) {
            "utf-16"
        } else {
            "utf-8-sig"
        }
    } else {
        requested
    };
    let text = match encoding {
        "utf-8" => String::from_utf8(raw.to_vec()).map_err(|_| "UTF-8 decode failed")?,
        "utf-8-sig" => String::from_utf8(
            raw.strip_prefix(&[0xef, 0xbb, 0xbf])
                .unwrap_or(raw)
                .to_vec(),
        )
        .map_err(|_| "UTF-8 decode failed")?,
        "utf-16" | "utf-16-le" | "utf-16-be" => {
            let (raw, little) = match encoding {
                "utf-16-le" => (raw, true),
                "utf-16-be" => (raw, false),
                _ if raw.starts_with(&[0xff, 0xfe]) => (&raw[2..], true),
                _ if raw.starts_with(&[0xfe, 0xff]) => (&raw[2..], false),
                _ => return Err("UTF-16 requires BOM; choose endianness explicitly".into()),
            };
            if raw.len() % 2 != 0 {
                return Err("Invalid UTF-16 length".into());
            }
            let units = raw
                .chunks_exact(2)
                .map(|p| {
                    if little {
                        u16::from_le_bytes([p[0], p[1]])
                    } else {
                        u16::from_be_bytes([p[0], p[1]])
                    }
                })
                .collect::<Vec<_>>();
            String::from_utf16(&units).map_err(|_| "UTF-16 decode failed")?
        }
        "utf-32" => {
            let (raw, little) = if raw.starts_with(&[0xff, 0xfe, 0, 0]) {
                (&raw[4..], true)
            } else if raw.starts_with(&[0, 0, 0xfe, 0xff]) {
                (&raw[4..], false)
            } else {
                return Err("UTF-32 requires BOM".into());
            };
            if raw.len() % 4 != 0 {
                return Err("Invalid UTF-32 length".into());
            }
            let mut s = String::new();
            for p in raw.chunks_exact(4) {
                let n = if little {
                    u32::from_le_bytes([p[0], p[1], p[2], p[3]])
                } else {
                    u32::from_be_bytes([p[0], p[1], p[2], p[3]])
                };
                s.push(char::from_u32(n).ok_or("Invalid UTF-32 codepoint")?);
            }
            s
        }
        "cp1251" | "cp1252" => {
            if raw.iter().any(|b| {
                if encoding == "cp1251" {
                    *b == 0x98
                } else {
                    matches!(*b, 0x81 | 0x8d | 0x8f | 0x90 | 0x9d)
                }
            }) {
                return Err("Undefined legacy encoding byte".into());
            }
            let e = if encoding == "cp1251" {
                encoding_rs::WINDOWS_1251
            } else {
                encoding_rs::WINDOWS_1252
            };
            e.decode_without_bom_handling_and_without_replacement(raw)
                .ok_or("Legacy encoding decode failed")?
                .into_owned()
        }
        _ => return Err("Unsupported encoding".into()),
    };
    if text.contains('\0') {
        return Err("Unexpected NUL; check encoding".into());
    }
    Ok((text, encoding.into()))
}
#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Plain,
    Quoted,
    Closed,
}
fn parse(text: &str, name: &str, delim: u8, encoding: &str) -> Result<Table> {
    let bytes = text.as_bytes();
    let mut i = 0;
    let mut state = State::Start;
    let mut field = Vec::new();
    let mut row = Vec::new();
    let mut records: Vec<Vec<String>> = Vec::new();
    let mut active = false;
    fn push(field: &mut Vec<u8>, row: &mut Vec<String>) -> Result<()> {
        if row.len() >= MAX_COLS {
            return Err("Too many columns".into());
        }
        let s = String::from_utf8(std::mem::take(field)).map_err(|_| "Invalid UTF-8 field")?;
        if s.chars().count() > 131072 {
            return Err("Oversized CSV field".into());
        }
        row.push(s);
        Ok(())
    }
    fn finish(row: &mut Vec<String>, records: &mut Vec<Vec<String>>) -> Result<()> {
        if records.is_empty() && row.is_empty() {
            return Err("Missing header row".into());
        }
        if let Some(head) = records.first() {
            if row.len() != head.len() {
                return Err(format!(
                    "Column count mismatch at logical record {}",
                    records.len() + 1
                ));
            }
            if records.len() > MAX_ROWS || records.len() * head.len() > MAX_CELLS {
                return Err("Table record/cell limit exceeded".into());
            }
        }
        records.push(std::mem::take(row));
        Ok(())
    }
    while i < bytes.len() {
        let b = bytes[i];
        i += 1;
        match state {
            State::Quoted => {
                if b == b'"' {
                    if bytes.get(i) == Some(&b'"') {
                        field.push(b'"');
                        i += 1;
                    } else {
                        state = State::Closed;
                    }
                } else {
                    field.push(b)
                }
            }
            _ => {
                if b == delim {
                    push(&mut field, &mut row)?;
                    state = State::Start;
                    active = true;
                } else if b == b'\r' || b == b'\n' {
                    if b == b'\r' && bytes.get(i) == Some(&b'\n') {
                        i += 1;
                    }
                    if active || !row.is_empty() {
                        push(&mut field, &mut row)?;
                    }
                    finish(&mut row, &mut records)?;
                    state = State::Start;
                    active = false;
                } else if state == State::Closed {
                    return Err("Malformed CSV: text after closing quote".into());
                } else if state == State::Start && b == b'"' {
                    state = State::Quoted;
                    active = true;
                } else {
                    field.push(b);
                    state = State::Plain;
                    active = true;
                }
            }
        }
        if field.len() > MAX_FIELD {
            return Err("Oversized CSV field".into());
        }
    }
    if state == State::Quoted {
        return Err("Unterminated quoted CSV field".into());
    }
    if active || !row.is_empty() {
        push(&mut field, &mut row)?;
        finish(&mut row, &mut records)?;
    }
    if records.is_empty() {
        return Err("Missing header row".into());
    }
    let headers = records.remove(0);
    Ok(Table {
        headers,
        rows: records,
        delimiter: name.into(),
        encoding: encoding.into(),
    })
}
fn validate_header(t: Table) -> Result<Table> {
    let mut seen = HashSet::new();
    if t.headers.is_empty()
        || t.headers
            .iter()
            .any(|h| h.trim().is_empty() || !seen.insert(h))
    {
        return Err("Blank or duplicate header names".into());
    }
    Ok(t)
}
pub fn load(path: &Path, delimiter: &str, encoding: &str) -> Result<Table> {
    let initial = std::fs::metadata(path).map_err(|_| "Unable to read selected file")?;
    if !initial.is_file() || initial.len() > MAX_BYTES {
        return Err("Choose regular file up to 16 MiB".into());
    }
    let mut file = File::open(path).map_err(|_| "Unable to read selected file")?;
    let before = file
        .metadata()
        .map_err(|_| "Unable to read selected file")?;
    if !same(&initial, &before) {
        return Err("File changed before reading".into());
    }
    let mut bytes = Vec::new();
    Read::by_ref(&mut file)
        .take(MAX_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "Unable to read file")?;
    if bytes.len() as u64 > MAX_BYTES {
        return Err("File exceeds 16 MiB".into());
    }
    let after = file
        .metadata()
        .map_err(|_| "Unable to read selected file")?;
    let final_m = std::fs::metadata(path).map_err(|_| "Unable to read selected file")?;
    if !same(&before, &after) || !same(&after, &final_m) || bytes.len() as u64 != before.len() {
        return Err("File changed during reading; retry".into());
    }
    let (text, encoding) = decode(&bytes, encoding)?;
    if delimiter != "auto" {
        let b = DELIMITERS
            .iter()
            .find(|(n, _)| *n == delimiter)
            .ok_or("Unsupported delimiter")?
            .1;
        return validate_header(parse(&text, delimiter, b, &encoding)?);
    }
    let mut found = None;
    for (name, b) in DELIMITERS {
        if let Ok(candidate) = parse(&text, name, b, &encoding) {
            if candidate.headers.len() > 1 {
                if found.is_some() {
                    return Err("Ambiguous separator. Choose it explicitly.".into());
                }
                found = Some(candidate);
            }
        }
    }
    validate_header(found.ok_or("Cannot infer unique separator; choose explicitly.")?)
}

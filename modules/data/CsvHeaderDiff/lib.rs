pub mod common;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{BufReader, Read},
    path::Path,
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
fn delimiter(v: &str) -> Result<u8> {
    match v {
        "comma" => Ok(b','),
        "tab" => Ok(b'\t'),
        "semicolon" => Ok(b';'),
        "pipe" => Ok(b'|'),
        _ => Err("Choose comma/tab/semicolon/pipe explicitly".into()),
    }
}
#[derive(PartialEq, Eq)]
enum State {
    Start,
    Plain,
    Quoted,
    Closed,
}
pub fn read_header(p: &Path, d: &str) -> Result<Vec<String>> {
    let m = fs::symlink_metadata(p)?;
    if m.file_type().is_symlink() || !m.is_file() {
        return Err("Select regular file".into());
    }
    let mut reader = BufReader::new(fs::File::open(p)?);
    let mut prefix = [0u8; 3];
    let mut len = 0;
    while len < 3 {
        let n = reader.read(&mut prefix[len..])?;
        if n == 0 {
            break;
        }
        len += n
    }
    let start = if len == 3 && prefix == [0xef, 0xbb, 0xbf] {
        3
    } else {
        0
    };
    let iter = prefix[start..len]
        .iter()
        .copied()
        .map(Ok)
        .chain(reader.bytes());
    parse_header(iter, delimiter(d)?)
}
pub fn parse_text(s: &str, d: &str) -> Result<Vec<String>> {
    parse_header(
        s.trim_start_matches('\u{feff}').bytes().map(Ok),
        delimiter(d)?,
    )
}
fn parse_header(iter: impl Iterator<Item = std::io::Result<u8>>, d: u8) -> Result<Vec<String>> {
    let mut state = State::Start;
    let mut field = vec![];
    let mut fields = vec![];
    let (mut active, mut done) = (false, false);
    for (i, b) in iter.enumerate() {
        if i >= 1024 * 1024 {
            return Err("Header record exceeds 1 MiB".into());
        }
        let b = b?;
        if b == 0 {
            return Err("NUL in header".into());
        }
        if state == State::Quoted {
            if b == b'"' {
                state = State::Closed
            } else {
                field.push(b)
            }
            continue;
        }
        if state == State::Closed && b == b'"' {
            field.push(b'"');
            state = State::Quoted;
            continue;
        }
        if b == d {
            fields.push(
                String::from_utf8(std::mem::take(&mut field)).map_err(|_| "Header is not UTF-8")?,
            );
            if fields.len() >= 1024 {
                return Err("Header column limit".into());
            }
            state = State::Start;
            active = true;
        } else if b == b'\r' || b == b'\n' {
            done = true;
            break;
        } else if state == State::Closed {
            return Err("Unexpected text after quote".into());
        } else if b == b'"' {
            if state != State::Start {
                return Err("Quote inside unquoted header".into());
            }
            state = State::Quoted;
            active = true;
        } else {
            field.push(b);
            state = State::Plain;
            active = true
        }
    }
    if state == State::Quoted {
        return Err("Unclosed quoted header".into());
    }
    if !active && !done && fields.is_empty() {
        return Err("Empty input".into());
    }
    fields.push(String::from_utf8(field).map_err(|_| "Header is not UTF-8")?);
    Ok(fields)
}
#[derive(Serialize, Debug)]
pub struct Move {
    pub header: String,
    pub old_position: usize,
    pub new_position: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_columns: usize,
    pub new_columns: usize,
    pub added_occurrences: BTreeMap<String, usize>,
    pub removed_occurrences: BTreeMap<String, usize>,
    pub old_duplicates: BTreeMap<String, Vec<usize>>,
    pub new_duplicates: BTreeMap<String, Vec<usize>>,
    pub old_blank: usize,
    pub new_blank: usize,
    pub common_unique_order_changed: bool,
    pub common_unique_position_changes: Vec<Move>,
    pub note: &'static str,
}
fn index(v: &[String]) -> BTreeMap<String, Vec<usize>> {
    let mut m = BTreeMap::<String, Vec<usize>>::new();
    for (i, s) in v.iter().enumerate() {
        m.entry(s.clone()).or_default().push(i + 1)
    }
    m
}
pub fn compare(a: &[String], b: &[String]) -> Report {
    let x = index(a);
    let y = index(b);
    let keys: BTreeSet<_> = x.keys().chain(y.keys()).collect();
    let (mut added, mut removed, mut moves) = (BTreeMap::new(), BTreeMap::new(), vec![]);
    let mut common = BTreeSet::new();
    for k in keys {
        let l = x.get(k).map(Vec::len).unwrap_or(0);
        let r = y.get(k).map(Vec::len).unwrap_or(0);
        if l > r {
            removed.insert(k.clone(), l - r);
        }
        if r > l {
            added.insert(k.clone(), r - l);
        }
        if l == 1 && r == 1 {
            common.insert(k.clone());
            if x[k][0] != y[k][0] {
                moves.push(Move {
                    header: k.clone(),
                    old_position: x[k][0],
                    new_position: y[k][0],
                })
            }
        }
    }
    let old_order: Vec<_> = a.iter().filter(|s| common.contains(*s)).collect();
    let new_order: Vec<_> = b.iter().filter(|s| common.contains(*s)).collect();
    Report{old_columns:a.len(),new_columns:b.len(),added_occurrences:added,removed_occurrences:removed,old_duplicates:x.into_iter().filter(|(_,v)|v.len()>1).collect(),new_duplicates:y.into_iter().filter(|(_,v)|v.len()>1).collect(),old_blank:a.iter().filter(|s|s.trim().is_empty()).count(),new_blank:b.iter().filter(|s|s.trim().is_empty()).count(),common_unique_order_changed:old_order!=new_order,common_unique_position_changes:moves,note:"Exact case/space-sensitive headers; multiset counts preserve duplicates, common unique relative order separate from absolute position shifts. Only first logical record read, no data rows compared."}
}

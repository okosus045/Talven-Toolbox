pub mod table;
use serde::Serialize;
use std::{
    collections::{HashMap, HashSet},
    fs::OpenOptions,
    io::Write,
    path::Path,
};
pub use table::*;
const MAX_OUTPUT: usize = 64 * 1024 * 1024;
const MAX_OUTPUT_CELLS: usize = 2_000_000;
pub fn escape(s: &str) -> String {
    if s.starts_with(['\t', '\n', '\r']) || s.trim_start().starts_with(['=', '+', '-', '@']) {
        format!("'{s}")
    } else {
        s.into()
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    #[serde(rename = "join")]
    pub mode: String,
    pub left_rows: usize,
    pub right_rows: usize,
    pub matched_rows: usize,
    pub left_unmatched: usize,
    pub right_unmatched: usize,
    pub output_rows: usize,
    pub output_columns: usize,
    pub key_columns: usize,
    pub header_collisions_renamed: usize,
    pub formula_like_headers_escaped: usize,
    pub left_separator: String,
    pub right_separator: String,
}
#[derive(Clone, Debug)]
pub struct Plan {
    pub report: Report,
    pub headers: Vec<String>,
    left: Table,
    right: Table,
    left_cols: Vec<usize>,
    right_index: HashMap<Vec<String>, usize>,
    right_cols: Vec<usize>,
}
fn index(
    table: &Table,
    keys: &[String],
    side: &str,
) -> Result<(Vec<usize>, HashMap<Vec<String>, usize>)> {
    if keys.is_empty() || keys.iter().collect::<HashSet<_>>().len() != keys.len() {
        return Err(format!("{side}: choose distinct existing key column(s)"));
    }
    let cols = keys
        .iter()
        .map(|k| {
            table
                .headers
                .iter()
                .position(|h| h == k)
                .ok_or("Unknown key column")
        })
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let mut map = HashMap::new();
    for (i, row) in table.rows.iter().enumerate() {
        let key = cols.iter().map(|j| row[*j].clone()).collect::<Vec<_>>();
        if key.iter().any(|v| v.trim().is_empty()) {
            return Err(format!("{side}: blank key at logical record {}", i + 2));
        }
        if map.insert(key, i).is_some() {
            return Err(format!("{side}: duplicate key at logical record {}", i + 2));
        }
    }
    Ok((cols, map))
}
pub fn plan(
    left: Table,
    right: Table,
    left_keys: &[String],
    right_keys: Option<&[String]>,
    mode: &str,
) -> Result<Plan> {
    let right_keys = right_keys.unwrap_or(left_keys);
    if !matches!(mode, "inner" | "left") || left_keys.len() != right_keys.len() {
        return Err("Choose join mode and equally many left/right keys".into());
    }
    let (li, a) = index(&left, left_keys, "Left")?;
    let (ri, b) = index(&right, right_keys, "Right")?;
    let matched = a.keys().filter(|k| b.contains_key(*k)).count();
    let right_cols = (0..right.headers.len())
        .filter(|i| !ri.contains(i))
        .collect::<Vec<_>>();
    let mut headers = vec![];
    let mut used = HashSet::new();
    let mut collisions = 0;
    let mut formula = 0;
    let mut add = |name: &str, right_side: bool| {
        let mut candidate = escape(name);
        if candidate != name {
            formula += 1;
        }
        if used.contains(&candidate) {
            collisions += 1;
            let base = format!("{}.{name}", if right_side { "right" } else { "left" });
            candidate = escape(&base);
            let mut n = 2;
            while used.contains(&candidate) {
                candidate = escape(&format!("{base}_{n}"));
                n += 1;
            }
        }
        used.insert(candidate.clone());
        headers.push(candidate);
    };
    for name in &left.headers {
        add(name, false);
    }
    for i in &right_cols {
        add(&right.headers[*i], true);
    }
    let rows = if mode == "inner" { matched } else { a.len() };
    if rows * headers.len() > MAX_OUTPUT_CELLS {
        return Err("Output cell limit exceeded".into());
    }
    let report = Report {
        mode: mode.into(),
        left_rows: a.len(),
        right_rows: b.len(),
        matched_rows: matched,
        left_unmatched: a.len() - matched,
        right_unmatched: b.len() - matched,
        output_rows: rows,
        output_columns: headers.len(),
        key_columns: left_keys.len(),
        header_collisions_renamed: collisions,
        formula_like_headers_escaped: formula,
        left_separator: left.delimiter.clone(),
        right_separator: right.delimiter.clone(),
    };
    Ok(Plan {
        report,
        headers,
        left,
        right,
        left_cols: li,
        right_index: b,
        right_cols,
    })
}
pub fn rows(p: &Plan) -> impl Iterator<Item = Vec<String>> + '_ {
    p.left.rows.iter().filter_map(|row| {
        let key = p
            .left_cols
            .iter()
            .map(|i| row[*i].clone())
            .collect::<Vec<_>>();
        let other = p.right_index.get(&key).map(|i| &p.right.rows[*i]);
        if other.is_none() && p.report.mode == "inner" {
            return None;
        }
        let mut values = row.iter().map(|v| escape(v)).collect::<Vec<_>>();
        if let Some(r) = other {
            values.extend(p.right_cols.iter().map(|i| escape(&r[*i])));
        } else {
            values.extend(std::iter::repeat_n(String::new(), p.right_cols.len()));
        }
        Some(values)
    })
}
fn field(s: &str) -> String {
    if s.contains([',', '"', '\n', '\r']) {
        format!("\"{}\"", s.replace('"', "\"\""))
    } else {
        s.into()
    }
}
fn line(row: &[String]) -> Vec<u8> {
    (row.iter().map(|s| field(s)).collect::<Vec<_>>().join(",") + "\r\n").into_bytes()
}
pub fn export(p: &Plan, path: &Path) -> Result<()> {
    let header = line(&p.headers);
    let mut size = 3 + header.len();
    for row in rows(p) {
        size += line(&row).len();
        if size > MAX_OUTPUT {
            return Err("Encoded output exceeds 64 MiB limit".into());
        }
    }
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new output")?;
    f.write_all(&[0xef, 0xbb, 0xbf])
        .and_then(|_| f.write_all(&header))
        .map_err(|_| "Cannot write output")?;
    for row in rows(p) {
        f.write_all(&line(&row))
            .map_err(|_| "Cannot write output")?;
    }
    Ok(())
}
pub fn save_report(p: &Plan, path: &Path) -> Result<()> {
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new report")?;
    serde_json::to_writer_pretty(&mut f, &p.report).map_err(|_| "Cannot write report")?;
    f.write_all(b"\n").map_err(|_| "Cannot write report".into())
}

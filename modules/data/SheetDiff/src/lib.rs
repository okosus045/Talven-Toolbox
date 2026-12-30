pub mod table;
use serde::Serialize;
use std::{
    collections::{HashMap, HashSet},
    fs::OpenOptions,
    io::Write,
    path::Path,
};
pub use table::*;
pub const MAX_PREVIEW: usize = 100;
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub left_rows: usize,
    pub right_rows: usize,
    pub key_columns: usize,
    pub missing_rows: usize,
    pub new_rows: usize,
    pub changed_rows: usize,
    pub unchanged_rows: usize,
    pub changed_shared_cells: usize,
    pub shared_nonkey_columns: usize,
    pub columns_only_left: usize,
    pub columns_only_right: usize,
    pub left_separator: String,
    pub right_separator: String,
}
#[derive(Clone, Debug, Serialize)]
pub struct Detail {
    pub status: String,
    pub key: Vec<String>,
    pub changed_shared_cells: usize,
}
fn index<'a>(
    table: &'a Table,
    keys: &[String],
    side: &str,
) -> Result<HashMap<Vec<&'a str>, usize>> {
    let cols: Vec<usize> = keys
        .iter()
        .map(|k| {
            table
                .headers
                .iter()
                .position(|x| x == k)
                .ok_or("Selected key missing")
        })
        .collect::<std::result::Result<_, _>>()?;
    let mut map = HashMap::new();
    for (i, row) in table.rows.iter().enumerate() {
        let key = cols.iter().map(|c| row[*c].as_str()).collect::<Vec<_>>();
        if key.iter().any(|v| v.trim().is_empty()) {
            return Err(format!("{side}: blank key at logical record {}", i + 2));
        }
        if map.insert(key, i).is_some() {
            return Err(format!("{side}: duplicate key at logical record {}", i + 2));
        }
    }
    Ok(map)
}
pub fn compare(
    left: &Table,
    right: &Table,
    keys: &[String],
    preview: bool,
) -> Result<(Report, Vec<Detail>)> {
    if keys.is_empty() || keys.iter().collect::<HashSet<_>>().len() != keys.len() {
        return Err("Select distinct key columns".into());
    }
    let a = index(left, keys, "Left")?;
    let b = index(right, keys, "Right")?;
    let common = left
        .headers
        .iter()
        .enumerate()
        .filter(|(_, h)| !keys.contains(h))
        .filter_map(|(i, h)| right.headers.iter().position(|x| x == h).map(|j| (i, j)))
        .collect::<Vec<_>>();
    let mut report = Report {
        left_rows: a.len(),
        right_rows: b.len(),
        key_columns: keys.len(),
        missing_rows: 0,
        new_rows: 0,
        changed_rows: 0,
        unchanged_rows: 0,
        changed_shared_cells: 0,
        shared_nonkey_columns: common.len(),
        columns_only_left: left
            .headers
            .iter()
            .filter(|h| !right.headers.contains(h))
            .count(),
        columns_only_right: right
            .headers
            .iter()
            .filter(|h| !left.headers.contains(h))
            .count(),
        left_separator: left.delimiter.clone(),
        right_separator: right.delimiter.clone(),
    };
    let mut details = vec![];
    let mut note = |status: &str, key: &Vec<&str>, diffs| {
        if preview && details.len() < MAX_PREVIEW {
            details.push(Detail {
                status: status.into(),
                key: key.iter().map(|v| v.to_string()).collect(),
                changed_shared_cells: diffs,
            });
        }
    };
    let lc = keys
        .iter()
        .map(|k| left.headers.iter().position(|h| h == k).unwrap())
        .collect::<Vec<_>>();
    let rc = keys
        .iter()
        .map(|k| right.headers.iter().position(|h| h == k).unwrap())
        .collect::<Vec<_>>();
    for row in &left.rows {
        let key = lc.iter().map(|i| row[*i].as_str()).collect::<Vec<_>>();
        if let Some(j) = b.get(&key) {
            let other = &right.rows[*j];
            let diffs = common.iter().filter(|(i, j)| row[*i] != other[*j]).count();
            if diffs == 0 {
                report.unchanged_rows += 1;
            } else {
                report.changed_rows += 1;
                report.changed_shared_cells += diffs;
                note("changed", &key, diffs);
            }
        } else {
            report.missing_rows += 1;
            note("missing", &key, 0);
        }
    }
    for row in &right.rows {
        let key = rc.iter().map(|i| row[*i].as_str()).collect::<Vec<_>>();
        if !a.contains_key(&key) {
            report.new_rows += 1;
            note("new", &key, 0);
        }
    }
    Ok((report, details))
}
pub fn save_report(path: &Path, report: &Report) -> Result<()> {
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new report")?;
    serde_json::to_writer_pretty(&mut file, report).map_err(|_| "Unable to write report")?;
    file.write_all(b"\n")
        .map_err(|_| "Unable to write report".into())
}

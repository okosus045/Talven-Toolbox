mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Serialize, Debug)]
pub struct Group {
    pub records: Vec<usize>,
}
#[derive(Serialize, Debug)]
pub struct Audit {
    pub data_records: usize,
    pub duplicate_groups: usize,
    pub duplicate_records: usize,
    pub missing_records: Vec<usize>,
    pub groups: Vec<Group>,
    pub notice: &'static str,
}
pub fn audit(p: &Path, columns: &[usize], trim: bool, fold: bool) -> Result<Audit, String> {
    if columns.is_empty() || columns.len() > 8 || columns.iter().any(|&i| i == 0 || i > 256) {
        return Err("Choose 1–8 one-based columns".into());
    }
    let mut sorted = columns.to_vec();
    sorted.sort_unstable();
    sorted.dedup();
    if sorted.len() != columns.len() {
        return Err("Duplicate column index".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid CSV header")?.len();
    if width == 0 || width > 256 || columns.iter().any(|&i| i > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut map: BTreeMap<Vec<String>, Vec<usize>> = BTreeMap::new();
    let mut a=Audit{data_records:0,duplicate_groups:0,duplicate_records:0,missing_records:vec![],groups:vec![],notice:"Record numbers exclude header (quoted multiline fields count as one record). No raw key values or header names exported."};
    for row in csv.records() {
        let row = row.map_err(|_| "Malformed or inconsistent CSV record")?;
        a.data_records += 1;
        if a.data_records > 50_000 {
            return Err("Record limit exceeded".into());
        }
        let mut key = vec![];
        for &col in columns {
            let s = row.get(col - 1).ok_or("Missing column")?;
            let s = if trim { s.trim() } else { s };
            if s.len() > 4096 {
                return Err("Selected key exceeds size limit".into());
            }
            key.push(if fold { s.to_lowercase() } else { s.to_owned() });
        }
        if key.iter().any(|s| s.is_empty()) {
            a.missing_records.push(a.data_records)
        } else {
            map.entry(key).or_default().push(a.data_records);
        }
    }
    for records in map.into_values().filter(|x| x.len() > 1) {
        a.duplicate_groups += 1;
        a.duplicate_records += records.len();
        a.groups.push(Group { records });
    }
    a.groups.sort_by_key(|g| g.records[0]);
    Ok(a)
}
pub fn save(p: &Path, r: &Audit) -> Result<(), String> {
    local::report(p, r)
}

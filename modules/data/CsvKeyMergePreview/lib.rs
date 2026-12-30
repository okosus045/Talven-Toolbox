mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Clone, Debug)]
pub struct Options {
    pub left_key: usize,
    pub right_key: usize,
    pub trim: bool,
    pub ignore_case: bool,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub left_rows: usize,
    pub right_rows: usize,
    pub left_duplicate_groups: usize,
    pub right_duplicate_groups: usize,
    pub left_blank_keys: usize,
    pub right_blank_keys: usize,
    pub common_keys: usize,
    pub left_only_keys: usize,
    pub right_only_keys: usize,
    pub potential_pairs: u64,
    pub exportable: bool,
    pub notice: &'static str,
}
struct Table {
    headers: Vec<String>,
    rows: Vec<Vec<String>>,
    groups: BTreeMap<String, Vec<usize>>,
    blank: usize,
}
pub struct Plan {
    pub summary: Summary,
    output: Option<Vec<u8>>,
}
fn load(p: &Path, col: usize, o: &Options) -> Result<Table, String> {
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let h = csv.headers().map_err(|_| "Invalid CSV header")?.clone();
    if col == 0 || col > h.len() || h.len() > 128 {
        return Err("Invalid key column or width".into());
    }
    let mut t = Table {
        headers: h.iter().map(str::to_owned).collect(),
        rows: vec![],
        groups: BTreeMap::new(),
        blank: 0,
    };
    for row in csv.records() {
        let row = row.map_err(|_| "Malformed/inconsistent CSV rows")?;
        if t.rows.len() >= 25_000
            || (t.rows.len() + 1) * h.len() > 500_000
            || row.iter().any(|s| s.len() > 128 * 1024)
        {
            return Err("CSV size limit exceeded".into());
        }
        let key = row.get(col - 1).ok_or("Missing key")?;
        let key = if o.trim { key.trim() } else { key };
        if key.len() > 4096 {
            return Err("Key size limit exceeded".into());
        }
        let key = if o.ignore_case {
            key.to_lowercase()
        } else {
            key.into()
        };
        if key.is_empty() {
            t.blank += 1
        } else {
            t.groups.entry(key).or_default().push(t.rows.len());
        }
        t.rows.push(row.iter().map(str::to_owned).collect());
    }
    Ok(t)
}
pub fn plan(left: &Path, right: &Path, o: &Options) -> Result<Plan, String> {
    let a = load(left, o.left_key, o)?;
    let b = load(right, o.right_key, o)?;
    let ad = a.groups.values().filter(|v| v.len() > 1).count();
    let bd = b.groups.values().filter(|v| v.len() > 1).count();
    let common = a
        .groups
        .keys()
        .filter(|k| b.groups.contains_key(*k))
        .count();
    let pairs = a
        .groups
        .iter()
        .filter_map(|(k, x)| b.groups.get(k).map(|y| x.len() as u64 * y.len() as u64))
        .sum();
    let mut r=Summary{left_rows:a.rows.len(),right_rows:b.rows.len(),left_duplicate_groups:ad,right_duplicate_groups:bd,left_blank_keys:a.blank,right_blank_keys:b.blank,common_keys:common,left_only_keys:a.groups.len()-common,right_only_keys:b.groups.len()-common,potential_pairs:pairs,exportable:ad==0&&bd==0&&a.blank==0&&b.blank==0,notice:"Exact one-to-one inner join only; duplicate/blank keys block export. Unmatched records omitted. Formula-like strings are retained, import output as text. No raw keys or values in summary."};
    let output = if r.exportable {
        let mut writer = csv::WriterBuilder::new()
            .quote_style(csv::QuoteStyle::Always)
            .from_writer(Vec::new());
        let headers = a
            .headers
            .iter()
            .enumerate()
            .map(|(i, h)| format!("left_{}_{h}", i + 1))
            .chain(
                b.headers
                    .iter()
                    .enumerate()
                    .map(|(i, h)| format!("right_{}_{h}", i + 1)),
            )
            .collect::<Vec<_>>();
        writer.write_record(headers).map_err(|_| "Write failed")?;
        let mut order: Vec<_> = a.groups.iter().collect();
        order.sort_by_key(|(_, idx)| idx[0]);
        for (k, x) in order {
            if let Some(y) = b.groups.get(k) {
                writer
                    .write_record(a.rows[x[0]].iter().chain(b.rows[y[0]].iter()))
                    .map_err(|_| "Write failed")?
            }
        }
        let bytes = writer.into_inner().map_err(|_| "Write failed")?;
        if bytes.len() > 24 * 1024 * 1024 {
            r.exportable = false;
            None
        } else {
            Some(bytes)
        }
    } else {
        None
    };
    Ok(Plan { summary: r, output })
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit merge confirmation required".into());
    }
    let b = r
        .output
        .as_ref()
        .ok_or("Export blocked by key or output limits")?;
    fileguard::save_new(p, b)
}

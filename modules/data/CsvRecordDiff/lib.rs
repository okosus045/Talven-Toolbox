pub mod common;
pub mod table;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Field {
    pub header: String,
    pub changed: usize,
    pub blank_to_value: usize,
    pub value_to_blank: usize,
    pub nonblank_changed: usize,
    pub blank_repr_changed: usize,
}
#[derive(Serialize, Debug)]
pub struct RowDetail {
    pub key: String,
    pub kind: &'static str,
    pub changed_fields: Vec<String>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_rows: usize,
    pub new_rows: usize,
    pub matched: usize,
    pub old_only: usize,
    pub new_only: usize,
    pub changed_matched: usize,
    pub unchanged_common_fields: usize,
    pub added_headers: Vec<String>,
    pub removed_headers: Vec<String>,
    pub common_fields: Vec<Field>,
    pub rows: Option<Vec<RowDetail>>,
    pub note: &'static str,
}
fn map<'a>(t: &'a table::Table, k: &str) -> Result<(usize, BTreeMap<&'a str, &'a Vec<String>>)> {
    let i = t
        .headers
        .iter()
        .position(|h| h == k)
        .ok_or("Selected key header absent")?;
    let mut r = BTreeMap::new();
    for (row, v) in t.rows.iter().enumerate() {
        if v.len() != t.headers.len() {
            return Err("Ragged record".into());
        }
        if v[i].trim().is_empty() {
            return Err(format!("Blank key at data row {}", row + 1).into());
        }
        if r.insert(v[i].as_str(), v).is_some() {
            return Err(format!("Duplicate key at data row {}", row + 1).into());
        }
    }
    Ok((i, r))
}
pub fn compare(
    a: &table::Table,
    b: &table::Table,
    key_a: &str,
    key_b: &str,
    details: bool,
) -> Result<Report> {
    let (ai, am) = map(a, key_a)?;
    let (bi, bm) = map(b, key_b)?;
    let ac: BTreeMap<_, _> = a
        .headers
        .iter()
        .enumerate()
        .filter(|(i, _)| *i != ai)
        .map(|(i, h)| (h, i))
        .collect();
    let bc: BTreeMap<_, _> = b
        .headers
        .iter()
        .enumerate()
        .filter(|(i, _)| *i != bi)
        .map(|(i, h)| (h, i))
        .collect();
    let mut fields: Vec<_> = ac
        .keys()
        .filter(|h| bc.contains_key(*h))
        .map(|h| Field {
            header: (**h).clone(),
            changed: 0,
            blank_to_value: 0,
            value_to_blank: 0,
            nonblank_changed: 0,
            blank_repr_changed: 0,
        })
        .collect();
    let keys: BTreeSet<_> = am.keys().chain(bm.keys()).collect();
    let (mut matched, mut old_only, mut new_only, mut changed_matched, mut unchanged) =
        (0, 0, 0, 0, 0);
    let mut rows = vec![];
    for k in keys {
        let mut changed = vec![];
        let kind = match (am.get(k), bm.get(k)) {
            (Some(x), Some(y)) => {
                matched += 1;
                let mut changed_any = false;
                for f in &mut fields {
                    let v = &x[ac[&f.header]];
                    let w = &y[bc[&f.header]];
                    if v != w {
                        changed_any = true;
                        f.changed += 1;
                        match (v.trim().is_empty(), w.trim().is_empty()) {
                            (true, false) => f.blank_to_value += 1,
                            (false, true) => f.value_to_blank += 1,
                            (false, false) => f.nonblank_changed += 1,
                            (true, true) => f.blank_repr_changed += 1,
                        }
                        if details {
                            changed.push(f.header.clone());
                        }
                    }
                }
                if changed_any {
                    changed_matched += 1;
                    "changed"
                } else {
                    unchanged += 1;
                    continue;
                }
            }
            (Some(_), None) => {
                old_only += 1;
                "old-only"
            }
            (None, Some(_)) => {
                new_only += 1;
                "new-only"
            }
            _ => unreachable!(),
        };
        if details {
            rows.push(RowDetail {
                key: (*k).into(),
                kind,
                changed_fields: changed,
            })
        }
    }
    Ok(Report{old_rows:a.rows.len(),new_rows:b.rows.len(),matched,old_only,new_only,changed_matched,unchanged_common_fields:unchanged,added_headers:bc.keys().filter(|h|!ac.contains_key(*h)).map(|h|(**h).clone()).collect(),removed_headers:ac.keys().filter(|h|!bc.contains_key(*h)).map(|h|(**h).clone()).collect(),common_fields:fields,rows:if details{Some(rows)}else{None},note:"Unique nonblank exact key identity, common headers compared by exact text. Blank transitions use trim. Added/removed columns separate, so unchanged_common_fields is not whole-row identity. No cell values except opt-in key IDs."})
}

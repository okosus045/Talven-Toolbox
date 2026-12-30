pub mod common;
pub mod table;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug, Clone)]
pub struct UnitProfile {
    pub label: String,
    pub rows: usize,
    pub numeric_rows: usize,
    pub non_numeric_rows: usize,
    pub missing_numeric_rows: usize,
    pub matches_expected: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub valid_numeric: usize,
    pub missing_numeric: usize,
    pub invalid_numeric: usize,
    pub expected_unit_rows: usize,
    pub missing_unit_rows: usize,
    pub unexpected_unit_rows: usize,
    pub distinct_nonblank_units: usize,
    pub mixed_units: bool,
    pub numeric_and_expected_rows: usize,
    pub label_profiles: Option<Vec<UnitProfile>>,
    pub note: &'static str,
}
pub fn audit(
    t: &table::Table,
    value_header: &str,
    unit_header: &str,
    expected: &str,
    details: bool,
) -> Result<Report> {
    let expected = expected.trim();
    if expected.is_empty() || expected.len() > 128 || expected.chars().any(|c| c.is_control()) {
        return Err("Expected unit must be 1–128 printable bytes".into());
    }
    if value_header == unit_header {
        return Err("Select distinct value and unit columns".into());
    }
    if t.rows.iter().any(|r| r.len() != t.headers.len()) {
        return Err("Invalid table geometry".into());
    }
    let col = |s: &str| {
        t.headers
            .iter()
            .position(|h| h == s)
            .ok_or("Header not found")
    };
    let (a, b) = (col(value_header)?, col(unit_header)?);
    let (
        mut valid_numeric,
        mut missing_numeric,
        mut invalid_numeric,
        mut expected_unit_rows,
        mut missing_unit_rows,
        mut unexpected_unit_rows,
        mut numeric_and_expected_rows,
    ) = (0, 0, 0, 0, 0, 0, 0);
    let mut set = BTreeSet::new();
    let mut map: BTreeMap<&str, (usize, usize, usize, usize)> = BTreeMap::new();
    for row in &t.rows {
        let (v, u) = (row[a].trim(), row[b].trim());
        let missing = v.is_empty();
        let valid = !missing && v.parse::<f64>().is_ok_and(|n| n.is_finite());
        if missing {
            missing_numeric += 1
        } else if valid {
            valid_numeric += 1
        } else {
            invalid_numeric += 1
        }
        if u.is_empty() {
            missing_unit_rows += 1
        } else {
            set.insert(u);
            if u == expected {
                expected_unit_rows += 1;
                if valid {
                    numeric_and_expected_rows += 1
                }
            } else {
                unexpected_unit_rows += 1
            }
        }
        if details {
            let r = map.entry(u).or_insert((0, 0, 0, 0));
            r.0 += 1;
            if missing {
                r.3 += 1
            } else if valid {
                r.1 += 1
            } else {
                r.2 += 1
            }
        }
    }
    let label_profiles = if details {
        Some(
            map.into_iter()
                .map(
                    |(u, (rows, numeric_rows, non_numeric_rows, missing_numeric_rows))| {
                        UnitProfile {
                            label: u.into(),
                            rows,
                            numeric_rows,
                            non_numeric_rows,
                            missing_numeric_rows,
                            matches_expected: u == expected,
                        }
                    },
                )
                .collect(),
        )
    } else {
        None
    };
    Ok(Report{rows:t.rows.len(),valid_numeric,missing_numeric,invalid_numeric,expected_unit_rows,missing_unit_rows,unexpected_unit_rows,distinct_nonblank_units:set.len(),mixed_units:set.len()>1,numeric_and_expected_rows,label_profiles,note:"Exact case-sensitive trimmed unit labels, no conversion or dimensional inference. Numeric checks only finite f64; unit consistency does not prove correctness."})
}

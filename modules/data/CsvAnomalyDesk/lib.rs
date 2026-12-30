pub mod table;
use serde::Serialize;
use std::{collections::HashSet, fs, io::Write, path::Path};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Numeric {
    pub q1: f64,
    pub median: f64,
    pub q3: f64,
    pub min: f64,
    pub max: f64,
}
#[derive(Serialize, Debug)]
pub struct Column {
    pub header: String,
    pub blank: usize,
    pub distinct_nonblank: usize,
    pub duplicate_nonblank: usize,
    pub numeric_count: usize,
    pub non_numeric_count: usize,
    pub outliers: Option<usize>,
    pub numeric_summary: Option<Numeric>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub columns: usize,
    pub duplicate_rows: usize,
    pub rows_with_blanks: usize,
    pub blank_cells: usize,
    pub delimiter: String,
    pub encoding: String,
    pub iqr_multiplier: f64,
    pub profiles: Vec<Column>,
    pub note: &'static str,
}
fn quantile(sorted: &[f64], q: f64) -> f64 {
    let k = q * (sorted.len() - 1) as f64;
    let i = k.floor() as usize;
    let j = k.ceil() as usize;
    let t = k - i as f64;
    sorted[i] * (1. - t) + sorted[j] * t
}
pub fn analyze(t: &table::Table, k: f64, show_stats: bool) -> Result<Report> {
    if !k.is_finite() || !(0.1..=10.).contains(&k) {
        return Err("IQR multiplier 0.1–10".into());
    }
    if t.headers.is_empty() || t.rows.iter().any(|r| r.len() != t.headers.len()) {
        return Err("Invalid table geometry".into());
    }
    let mut row_set = HashSet::new();
    let dup = t.rows.iter().filter(|r| !row_set.insert(*r)).count();
    let rows_with_blanks = t
        .rows
        .iter()
        .filter(|r| r.iter().any(|v| v.trim().is_empty()))
        .count();
    let mut profiles = vec![];
    for (i, h) in t.headers.iter().enumerate() {
        let (mut blank, mut invalid) = (0, 0);
        let mut distinct = HashSet::new();
        let mut numeric = vec![];
        for r in &t.rows {
            let v = &r[i];
            if v.trim().is_empty() {
                blank += 1;
                continue;
            }
            distinct.insert(v);
            match v.trim().parse::<f64>() {
                Ok(x) if x.is_finite() => numeric.push(x),
                _ => invalid += 1,
            }
        }
        let numeric_count = numeric.len();
        let (outliers, summary) = if invalid == 0 && numeric.len() >= 4 {
            numeric.sort_by(f64::total_cmp);
            let q1 = quantile(&numeric, 0.25);
            let q3 = quantile(&numeric, 0.75);
            let median = quantile(&numeric, 0.5);
            if ![q1, q3, median].iter().all(|v| v.is_finite()) {
                (None, None)
            } else {
                let scale = q1
                    .abs()
                    .max(q3.abs())
                    .max(numeric.first().unwrap().abs())
                    .max(numeric.last().unwrap().abs())
                    .max(1.);
                let spread = q3 / scale - q1 / scale;
                let low = q1 / scale - k * spread;
                let high = q3 / scale + k * spread;
                let n = numeric
                    .iter()
                    .filter(|&&x| x / scale < low || x / scale > high)
                    .count();
                (
                    Some(n),
                    if show_stats {
                        Some(Numeric {
                            q1,
                            median,
                            q3,
                            min: numeric[0],
                            max: *numeric.last().unwrap(),
                        })
                    } else {
                        None
                    },
                )
            }
        } else {
            (None, None)
        };
        profiles.push(Column {
            header: h.clone(),
            blank,
            distinct_nonblank: distinct.len(),
            duplicate_nonblank: t.rows.len() - blank - distinct.len(),
            numeric_count,
            non_numeric_count: invalid,
            outliers,
            numeric_summary: summary,
        });
    }
    Ok(Report{rows:t.rows.len(),columns:t.headers.len(),duplicate_rows:dup,rows_with_blanks,blank_cells:profiles.iter().map(|p|p.blank).sum(),delimiter:t.delimiter.clone(),encoding:t.encoding.clone(),iqr_multiplier:k,profiles,note:"Exact row/value equality; whitespace-only blanks; IQR outliers on all-finite-numeric columns (>=4). Heuristic only, not errors/proof of fraud."})
}
pub fn save(r: &Report, p: &Path) -> Result<()> {
    let bytes = serde_json::to_vec_pretty(r)?;
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)?;
    f.write_all(&bytes)?;
    f.sync_all()?;
    Ok(())
}

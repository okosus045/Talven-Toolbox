mod fileguard;
mod local;
use chrono::NaiveDate;
use serde::{Deserialize, Serialize};
use std::{collections::BTreeSet, path::Path};
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Item {
    label: String,
    last_success: Option<String>,
    max_age_days: u32,
}
#[derive(Serialize, Debug)]
pub struct Row {
    pub entry: usize,
    pub label: Option<String>,
    pub age_days: Option<i64>,
    pub policy_days: u32,
    pub state: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Audit {
    pub as_of: String,
    pub fresh: usize,
    pub stale: usize,
    pub unknown: usize,
    pub future: usize,
    pub rows: Vec<Row>,
    pub notice: &'static str,
}
fn date(s: &str) -> Result<NaiveDate, String> {
    if s.len() != 10 {
        return Err("Use YYYY-MM-DD date".into());
    }
    let d = NaiveDate::parse_from_str(s, "%Y-%m-%d").map_err(|_| "Invalid date")?;
    if d.format("%Y-%m-%d").to_string() != s {
        return Err("Use YYYY-MM-DD".into());
    }
    Ok(d)
}
pub fn audit(p: &Path, as_of: &str, names: bool) -> Result<Audit, String> {
    let asof = date(as_of)?;
    let text = local::read(p, 1024 * 1024)?;
    let items: Vec<Item> = serde_json::from_str(&text)
        .map_err(|_| "Manifest must be an array of label,last_success,max_age_days")?;
    if items.is_empty() || items.len() > 10_000 {
        return Err("Choose 1–10000 manifest entries".into());
    }
    let mut a = Audit {
        as_of: as_of.into(),
        fresh: 0,
        stale: 0,
        unknown: 0,
        future: 0,
        rows: vec![],
        notice: "Manifest claims only. No backups opened, no integrity/restore verification.",
    };
    let mut seen = BTreeSet::new();
    for (i, x) in items.into_iter().enumerate() {
        if x.label.trim().is_empty()
            || x.label.len() > 256
            || x.max_age_days > 36500
            || !seen.insert(x.label.to_lowercase())
        {
            return Err("Invalid or duplicate label/policy".into());
        }
        let age = x
            .last_success
            .as_deref()
            .map(date)
            .transpose()?
            .map(|d| (asof - d).num_days());
        let state = match age {
            None => {
                a.unknown += 1;
                "unknown"
            }
            Some(n) if n < 0 => {
                a.future += 1;
                "future"
            }
            Some(n) if n > x.max_age_days as i64 => {
                a.stale += 1;
                "stale"
            }
            _ => {
                a.fresh += 1;
                "fresh"
            }
        };
        a.rows.push(Row {
            entry: i + 1,
            label: names.then(|| {
                x.label
                    .chars()
                    .map(|c| if c.is_control() { '�' } else { c })
                    .collect()
            }),
            age_days: age,
            policy_days: x.max_age_days,
            state,
        });
    }
    Ok(a)
}
pub fn save(p: &Path, a: &Audit) -> Result<(), String> {
    local::report(p, a)
}

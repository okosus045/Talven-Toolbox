mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Clone, Debug)]
pub struct Options {
    pub group: usize,
    pub sum: Option<usize>,
    pub scale: u32,
    pub include_labels: bool,
    pub include_sums: bool,
}
#[derive(Serialize, Debug)]
pub struct Group {
    pub index: usize,
    pub label: Option<String>,
    pub count: usize,
    pub valid_sum_cells: usize,
    pub missing_sum_cells: usize,
    pub invalid_sum_cells: usize,
    pub sum: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub groups: Vec<Group>,
    pub invalid_sum_cells: usize,
    pub missing_sum_cells: usize,
    pub notice: &'static str,
}
#[derive(Default)]
struct Acc {
    count: usize,
    valid: usize,
    missing: usize,
    invalid: usize,
    total: i128,
}
fn fixed(s: &str, scale: u32) -> Option<i128> {
    let s = s.trim();
    let neg = s.starts_with('-');
    let s = s.strip_prefix(['+', '-']).unwrap_or(s);
    let (a, b) = s.split_once('.').unwrap_or((s, ""));
    if a.is_empty()
        || a.len() > 24
        || b.len() > scale as usize
        || !a.bytes().chain(b.bytes()).all(|c| c.is_ascii_digit())
    {
        return None;
    }
    let base = 10i128.pow(scale);
    let whole = a.parse::<i128>().ok()?.checked_mul(base)?;
    let fraction = if b.is_empty() {
        0
    } else {
        b.parse::<i128>()
            .ok()?
            .checked_mul(10i128.pow(scale - b.len() as u32))?
    };
    let n = whole.checked_add(fraction)?;
    Some(if neg { -n } else { n })
}
fn display(n: i128, scale: u32) -> String {
    let a = n.unsigned_abs();
    if scale == 0 {
        return n.to_string();
    }
    let base = 10u128.pow(scale);
    format!(
        "{}{}.{:0width$}",
        if n < 0 { "-" } else { "" },
        a / base,
        a % base,
        width = scale as usize
    )
}
pub fn inspect(p: &Path, o: &Options) -> Result<Report, String> {
    if o.group == 0 || o.scale > 6 || o.sum == Some(0) {
        return Err("Invalid group/sum column or scale".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let width = csv.headers().map_err(|_| "Invalid CSV header")?.len();
    if width > 256 || o.group > width || o.sum.is_some_and(|x| x > width) {
        return Err("Column outside header or width limit".into());
    }
    let mut groups: BTreeMap<String, Acc> = BTreeMap::new();
    let mut rows = 0;
    let mut invalid = 0;
    let mut missing = 0;
    for row in csv.records() {
        let row = row.map_err(|_| "Inconsistent CSV record")?;
        rows += 1;
        if rows > 50_000 || rows * width > 1_000_000 {
            return Err("Record/cell limit exceeded".into());
        }
        let key = row.get(o.group - 1).ok_or("Missing group")?;
        if key.len() > 4096 {
            return Err("Group key exceeds limit".into());
        }
        if groups.len() >= 10_000 && !groups.contains_key(key) {
            return Err("Group limit exceeded".into());
        }
        let acc = groups.entry(key.to_owned()).or_default();
        acc.count += 1;
        if let Some(col) = o.sum {
            let s = row.get(col - 1).ok_or("Missing sum column")?;
            if s.trim().is_empty() {
                acc.missing += 1;
                missing += 1
            } else if let Some(n) = fixed(s, o.scale) {
                acc.total = acc.total.checked_add(n).ok_or("Sum overflow")?;
                acc.valid += 1
            } else {
                acc.invalid += 1;
                invalid += 1
            }
        }
    }
    let groups = groups
        .into_iter()
        .enumerate()
        .map(|(i, (key, a))| Group {
            index: i + 1,
            label: o.include_labels.then(|| {
                key.chars()
                    .take(256)
                    .map(|c| if c.is_control() { '�' } else { c })
                    .collect()
            }),
            count: a.count,
            valid_sum_cells: a.valid,
            missing_sum_cells: a.missing,
            invalid_sum_cells: a.invalid,
            sum: (o.include_sums && o.sum.is_some() && a.valid > 0)
                .then(|| display(a.total, o.scale)),
        })
        .collect();
    Ok(Report{rows,groups,invalid_sum_cells:invalid,missing_sum_cells:missing,notice:"Exact fixed-point decimals only, no rounding/exponents/locale grouping. Invalid and blank cells excluded; partial sum is not complete. Labels and sums opt-in; raw cells never output."})
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}

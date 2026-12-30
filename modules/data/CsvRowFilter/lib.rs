mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Clone, Copy, Debug)]
pub enum Op {
    Equal,
    NotEqual,
    Contains,
    Empty,
    Nonempty,
}
impl Op {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s {
            "eq" => Ok(Self::Equal),
            "ne" => Ok(Self::NotEqual),
            "contains" => Ok(Self::Contains),
            "empty" => Ok(Self::Empty),
            "nonempty" => Ok(Self::Nonempty),
            _ => Err("Choose eq/ne/contains/empty/nonempty".into()),
        }
    }
}
#[derive(Clone, Debug)]
pub struct Predicate {
    pub column: usize,
    pub op: Op,
    pub value: String,
    pub ignore_case: bool,
    pub trim: bool,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub source_rows: usize,
    pub selected_rows: usize,
    pub excluded_rows: usize,
    pub columns: usize,
    pub formula_like_fields: usize,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
}
fn normalized(s: &str, p: &Predicate) -> String {
    let s = if p.trim { s.trim() } else { s };
    if p.ignore_case {
        s.to_lowercase()
    } else {
        s.into()
    }
}
fn formula(s: &str) -> bool {
    s.starts_with(['\t', '\r', '\n'])
        || s.trim_start_matches(|c: char| {
            c.is_whitespace()
                || c.is_control()
                || matches!(c, '\u{feff}' | '\u{200b}' | '\u{200c}' | '\u{200d}')
        })
        .starts_with(['=', '+', '-', '@', '＝', '＋', '－', '＠'])
}
pub fn plan(p: &Path, pred: &Predicate) -> Result<Plan, String> {
    if pred.column == 0 || pred.column > 256 || pred.value.len() > 4096 {
        return Err("Invalid predicate".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut csv = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(text.as_bytes());
    let header = csv.headers().map_err(|_| "Invalid CSV header")?.clone();
    let width = header.len();
    if width == 0 || width > 256 || pred.column > width {
        return Err("Predicate column outside header".into());
    }
    let mut writer = csv::WriterBuilder::new()
        .quote_style(csv::QuoteStyle::Always)
        .from_writer(Vec::new());
    writer
        .write_record(&header)
        .map_err(|_| "CSV output failed")?;
    let mut r=Summary{source_rows:0,selected_rows:0,excluded_rows:0,columns:width,formula_like_fields:header.iter().filter(|s|formula(s)).count(),notice:"Selected rows only; parsed values preserved, including formula-like strings. Import as text and review; no spreadsheet execution or sanitization."};
    let value = normalized(&pred.value, pred);
    for row in csv.records() {
        let row = row.map_err(|_| "Invalid/inconsistent CSV rows")?;
        r.source_rows += 1;
        if r.source_rows > 50_000
            || r.source_rows * width > 1_000_000
            || row.iter().any(|s| s.len() > 128 * 1024)
        {
            return Err("CSV size limits exceeded".into());
        }
        let cell = normalized(
            row.get(pred.column - 1).ok_or("Missing source column")?,
            pred,
        );
        let yes = match pred.op {
            Op::Equal => cell == value,
            Op::NotEqual => cell != value,
            Op::Contains => cell.contains(&value),
            Op::Empty => cell.is_empty(),
            Op::Nonempty => !cell.is_empty(),
        };
        if yes {
            r.selected_rows += 1;
            r.formula_like_fields += row.iter().filter(|s| formula(s)).count();
            writer.write_record(&row).map_err(|_| "CSV write failed")?
        } else {
            r.excluded_rows += 1
        }
    }
    let output = writer.into_inner().map_err(|_| "CSV write failed")?;
    if output.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(Plan { summary: r, output })
}
pub fn read_value(p: &Path) -> Result<String, String> {
    local::read(p, 4096)
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit filter confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}

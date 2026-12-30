mod fileguard;
mod local;
use serde::{
    de::{Deserializer, MapAccess, Visitor},
    Serialize,
};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
#[derive(Serialize, Debug)]
pub struct Summary {
    pub rows: usize,
    pub columns: usize,
    pub null_cells: usize,
    pub missing_cells: usize,
    pub formula_like_fields: usize,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
}
struct ObjectVisitor;
impl<'de> Visitor<'de> for ObjectVisitor {
    type Value = BTreeMap<String, Value>;
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        f.write_str("JSON object")
    }
    fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Self::Value, M::Error> {
        let mut out = BTreeMap::new();
        while let Some((k, v)) = map.next_entry::<String, Value>()? {
            if out.len() >= 1024 || out.insert(k, v).is_some() {
                return Err(serde::de::Error::custom("duplicate or excessive keys"));
            }
        }
        Ok(out)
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
pub fn plan(p: &Path, fields: &[String], missing_empty: bool) -> Result<Plan, String> {
    let mut seen = BTreeSet::new();
    if fields.is_empty()
        || fields.len() > 128
        || fields.iter().any(|s| {
            s.is_empty() || s.len() > 256 || s.chars().any(|c| c.is_control()) || !seen.insert(s)
        })
    {
        return Err("Choose distinct nonempty field names".into());
    }
    let text = local::read(p, 8 * 1024 * 1024)?;
    let mut w = csv::WriterBuilder::new()
        .quote_style(csv::QuoteStyle::Always)
        .from_writer(Vec::new());
    w.write_record(fields).map_err(|_| "CSV write failed")?;
    let mut r=Summary{rows:0,columns:fields.len(),null_cells:0,missing_cells:0,formula_like_fields:fields.iter().filter(|s|formula(s)).count(),notice:"Selected top-level scalars only; null becomes empty, missing only with explicit option. Formula-like text is retained; import as text. No raw fields/values in summary."};
    for (i, line) in text.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        if i >= 50_000 || line.len() > 256 * 1024 || (r.rows + 1) * fields.len() > 1_000_000 {
            return Err("Line or cell limit exceeded".into());
        }
        let mut d = serde_json::Deserializer::from_str(line);
        let obj = d
            .deserialize_map(ObjectVisitor)
            .map_err(|_| format!("Invalid object on line {}", i + 1))?;
        d.end()
            .map_err(|_| format!("Trailing data on line {}", i + 1))?;
        let mut row = vec![];
        for field in fields {
            let cell = match obj.get(field) {
                None if missing_empty => {
                    r.missing_cells += 1;
                    String::new()
                }
                None => return Err(format!("Missing selected field on line {}", i + 1)),
                Some(Value::Null) => {
                    r.null_cells += 1;
                    String::new()
                }
                Some(Value::String(s)) => s.clone(),
                Some(Value::Bool(b)) => b.to_string(),
                Some(Value::Number(n)) => n.to_string(),
                _ => return Err(format!("Non-scalar selected field on line {}", i + 1)),
            };
            if cell.len() > 128 * 1024 {
                return Err("Selected cell too large".into());
            }
            if formula(&cell) {
                r.formula_like_fields += 1
            }
            row.push(cell)
        }
        w.write_record(row).map_err(|_| "CSV write failed")?;
        r.rows += 1;
    }
    let output = w.into_inner().map_err(|_| "CSV write failed")?;
    if output.len() > 24 * 1024 * 1024 {
        return Err("Output too large".into());
    }
    Ok(Plan { summary: r, output })
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit conversion confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}

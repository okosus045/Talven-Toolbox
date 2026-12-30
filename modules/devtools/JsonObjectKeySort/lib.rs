mod fileguard;
mod local;
mod strict;
use serde::Serialize;
use serde_json::Value;
use std::path::Path;
#[derive(Serialize, Debug)]
pub struct Summary {
    pub nodes: usize,
    pub objects: usize,
    pub input_bytes: usize,
    pub output_bytes: usize,
    pub changed: bool,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
}
pub fn plan(p: &Path, compact: bool) -> Result<Plan, String> {
    let text = local::read(p, 2 * 1024 * 1024)?;
    let check = strict::scan_text(&text)?;
    if check.duplicate_count > 0 {
        return Err("Duplicate decoded object key; refusing sort".into());
    }
    let value: Value = serde_json::from_str(&text).map_err(|_| "Invalid JSON")?;
    // serde_json default map is BTreeMap (preserve_order not enabled); recursively sorted on serialization.
    let mut output = if compact {
        serde_json::to_vec(&value)
    } else {
        serde_json::to_vec_pretty(&value)
    }
    .map_err(|_| "JSON write failed")?;
    output.push(b'\n');
    if output.len() > 16 * 1024 * 1024 {
        return Err("Formatted output exceeds limit".into());
    }
    let r=Summary{nodes:check.nodes,objects:check.objects,input_bytes:text.len(),output_bytes:output.len(),changed:output!=text.as_bytes(),notice:"Recursive decoded-key lexicographic order, arrays unchanged, arbitrary-precision numbers. Formatting/escaping changes. Not RFC8785 canonical JSON or cryptographic signature format. Output contains original values; review privacy."};
    Ok(Plan { summary: r, output })
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit key sort confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}

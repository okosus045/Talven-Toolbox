#![allow(dead_code)]
mod fileguard;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeSet,
    io::Read,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
const PER: u64 = 1024 * 1024 * 1024;
const TOTAL: u64 = 4 * 1024 * 1024 * 1024;
const MAX_MANIFEST: u64 = 1024 * 1024;
#[derive(Debug, Serialize)]
pub struct Row {
    pub entry: usize,
    pub name: Option<String>,
    pub status: &'static str,
}
#[derive(Debug, Serialize)]
pub struct Report {
    pub rows: Vec<Row>,
    pub matched: usize,
    pub mismatch: usize,
    pub unavailable: usize,
    pub total_bytes: u64,
    pub cancelled: bool,
    pub notice: &'static str,
}
fn path_ok(n: &str) -> bool {
    !n.is_empty()
        && n.len() < 1024
        && !n.starts_with('/')
        && !n.contains(['\\', ':', '\0'])
        && n.split('/').all(|c| {
            !c.is_empty()
                && c != "."
                && c != ".."
                && !c.ends_with(['.', ' '])
                && !c.chars().any(|c| {
                    c.is_control()
                        || "<>:\"|?*".contains(c)
                        || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                })
                && !matches!(
                    c.split('.')
                        .next()
                        .unwrap_or("")
                        .to_ascii_uppercase()
                        .as_str(),
                    "CON"
                        | "PRN"
                        | "AUX"
                        | "NUL"
                        | "COM1"
                        | "COM2"
                        | "COM3"
                        | "COM4"
                        | "COM5"
                        | "COM6"
                        | "COM7"
                        | "COM8"
                        | "COM9"
                        | "LPT1"
                        | "LPT2"
                        | "LPT3"
                        | "LPT4"
                        | "LPT5"
                        | "LPT6"
                        | "LPT7"
                        | "LPT8"
                        | "LPT9"
                )
        })
}
fn manifest(p: &Path) -> Result<Vec<(String, String)>, String> {
    let (mut f, m) = fileguard::open_regular(p, MAX_MANIFEST, true)?;
    let mut b = vec![];
    (&mut f)
        .take(MAX_MANIFEST + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() as u64 > MAX_MANIFEST || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Manifest too large or changed".into());
    }
    let s = std::str::from_utf8(&b).map_err(|_| "UTF-8 manifest required")?;
    let mut seen = BTreeSet::new();
    let mut result = vec![];
    for l in s.lines().filter(|l| !l.trim().is_empty()) {
        let (h, n) = l
            .split_once("  ")
            .or_else(|| l.split_once(" *"))
            .ok_or("Malformed SHA256SUMS row")?;
        if !path_ok(n)
            || h.len() != 64
            || !h.bytes().all(|c| c.is_ascii_hexdigit())
            || !seen.insert(n.to_lowercase())
            || result.len() >= 1000
        {
            return Err("Unsafe/ambiguous path, invalid digest or too many rows".into());
        }
        result.push((n.to_owned(), h.to_ascii_lowercase()));
    }
    if result.is_empty() {
        return Err("Empty manifest".into());
    }
    Ok(result)
}
fn hash(p: &Path, remaining: u64, c: &AtomicBool, budget: &mut u64) -> Result<String, String> {
    let (mut f, m) = fileguard::open_regular(p, remaining.min(PER), true)?;
    let mut h = Sha256::new();
    let mut b = vec![0u8; 1024 * 1024];
    let mut n = 0;
    loop {
        if c.load(Ordering::Relaxed) {
            return Err("Cancelled".into());
        }
        let k = f.read(&mut b).map_err(|_| "Read error")?;
        if k == 0 {
            break;
        }
        n += k as u64;
        *budget += k as u64;
        if n > remaining.min(PER) {
            return Err("File grew beyond limit".into());
        }
        h.update(&b[..k]);
    }
    if !fileguard::unchanged(p, &f, &m, n) {
        return Err("File changed during verification".into());
    }
    Ok(format!("{:x}", h.finalize()))
}
pub fn verify(
    root: &Path,
    manifest_path: &Path,
    names: bool,
    c: &AtomicBool,
    mut progress: impl FnMut(usize, usize),
) -> Result<Report, String> {
    fileguard::ordinary_tree(root)?;
    let entries = manifest(manifest_path)?;
    let mut r=Report{rows:vec![],matched:0,mismatch:0,unavailable:0,total_bytes:0,cancelled:false,notice:"Exact SHA-256 comparison of selected manifest entries only. Match does not validate publisher or safety."};
    let len = entries.len();
    for (i, (n, h)) in entries.into_iter().enumerate() {
        if c.load(Ordering::Relaxed) {
            r.cancelled = true;
            break;
        }
        let path = root.join(&n);
        let status = if r.total_bytes >= TOTAL {
            "budget_exhausted"
        } else {
            match hash(&path, TOTAL - r.total_bytes, c, &mut r.total_bytes) {
                Ok(d) if d == h => "match",
                Ok(_) => "mismatch",
                Err(_) => "unavailable",
            }
        };
        match status {
            "match" => r.matched += 1,
            "mismatch" => r.mismatch += 1,
            _ => r.unavailable += 1,
        }
        r.rows.push(Row {
            entry: i + 1,
            name: names.then_some(n),
            status,
        });
        progress(i + 1, len);
    }
    r.cancelled |= c.load(Ordering::Relaxed);
    Ok(r)
}
pub fn save(path: &Path, r: &Report) -> Result<(), String> {
    fileguard::save_new(
        path,
        &serde_json::to_vec_pretty(r).map_err(|_| "Report error")?,
    )
}

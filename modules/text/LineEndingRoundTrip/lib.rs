#![allow(dead_code)]
mod fileguard;
mod local;
use serde::Serialize;
use std::{io::Read, path::Path};
#[derive(Clone, Copy, Debug)]
pub enum Mode {
    Lf,
    Crlf,
}
impl Mode {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s {
            "lf" => Ok(Self::Lf),
            "crlf" => Ok(Self::Crlf),
            _ => Err("Choose lf or crlf".into()),
        }
    }
    fn bytes(self) -> &'static [u8] {
        match self {
            Self::Lf => b"\n",
            Self::Crlf => b"\r\n",
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Part<'a> {
    body: &'a [u8],
    end: &'a [u8],
}
fn split(b: &[u8]) -> Result<Vec<Part<'_>>, String> {
    let mut out = vec![];
    let mut pos = 0;
    while pos < b.len() {
        if out.len() >= 200_000 {
            return Err("Line count limit exceeded".into());
        }
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\r' | b'\n') {
            pos += 1
        }
        let body = &b[start..pos];
        let start = pos;
        if pos < b.len() {
            if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
                pos += 2
            } else {
                pos += 1
            }
        }
        out.push(Part {
            body,
            end: &b[start..pos],
        });
    }
    Ok(out)
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub input_bytes: usize,
    pub output_bytes: usize,
    pub lines: usize,
    pub original_lf: usize,
    pub original_crlf: usize,
    pub original_cr: usize,
    pub original_final_newline: bool,
    pub original_split_roundtrip: bool,
    pub normalized_payloads_equal: bool,
    pub normalized_endings_valid: bool,
    pub changed: bool,
    pub target: &'static str,
    pub notice: &'static str,
}
pub struct Plan {
    pub summary: Summary,
    output: Vec<u8>,
}
pub fn plan(p: &Path, mode: Mode) -> Result<Plan, String> {
    let (mut f, m) = fileguard::open_regular(p, 8 * 1024 * 1024, true)?;
    let mut b = vec![];
    (&mut f)
        .take(8 * 1024 * 1024 + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() > 8 * 1024 * 1024 || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed or too large".into());
    }
    if std::str::from_utf8(&b).is_err() || b.contains(&0) {
        return Err("Strict UTF-8 text without NUL required".into());
    }
    let parts = split(&b)?;
    let mut reconstructed = vec![];
    let mut output = vec![];
    let (mut lf, mut crlf, mut cr) = (0, 0, 0);
    for p in &parts {
        reconstructed.extend_from_slice(p.body);
        reconstructed.extend_from_slice(p.end);
        output.extend_from_slice(p.body);
        if !p.end.is_empty() {
            match p.end {
                b"\n" => lf += 1,
                b"\r\n" => crlf += 1,
                b"\r" => cr += 1,
                _ => unreachable!(),
            }
            output.extend_from_slice(mode.bytes());
        }
    }
    let original_split_roundtrip = reconstructed == b;
    let norm = split(&output)?;
    let normalized_payloads_equal = norm.len() == parts.len()
        && parts
            .iter()
            .zip(&norm)
            .all(|(a, b)| a.body == b.body && a.end.is_empty() == b.end.is_empty());
    let normalized_endings_valid = norm
        .iter()
        .all(|p| p.end.is_empty() || p.end == mode.bytes());
    if !original_split_roundtrip || !normalized_payloads_equal || !normalized_endings_valid {
        return Err("Round-trip verification failed".into());
    }
    Ok(Plan{summary:Summary{input_bytes:b.len(),output_bytes:output.len(),lines:parts.len(),original_lf:lf,original_crlf:crlf,original_cr:cr,original_final_newline:parts.last().is_some_and(|p|!p.end.is_empty()),original_split_roundtrip,normalized_payloads_equal,normalized_endings_valid,changed:b!=output,target:if matches!(mode,Mode::Lf){"lf"}else{"crlf"},notice:"Original split/reassembly byte-identical; normalized split preserves each line payload and end presence. Normalized copy alone cannot recover original mixed endings. No raw bytes in report; new copy only."},output})
}
pub fn export(p: &Path, r: &Plan, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit normalization confirmation required".into());
    }
    fileguard::save_new(p, &r.output)
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}

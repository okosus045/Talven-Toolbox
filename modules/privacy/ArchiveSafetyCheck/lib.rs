#![allow(dead_code)]
mod fileguard;
use serde::Serialize;
use std::{
    collections::BTreeSet,
    io::{Read, Seek, SeekFrom},
    path::Path,
};
const MAX_FILE: u64 = 4 * 1024 * 1024 * 1024 - 1;
const MAX_CD: usize = 16 * 1024 * 1024;
#[derive(Debug, Serialize)]
pub struct Finding {
    pub entry: usize,
    pub name: Option<String>,
    pub flags: Vec<&'static str>,
}
#[derive(Debug, Serialize)]
pub struct Report {
    pub entries: usize,
    pub compressed_bytes: u64,
    pub declared_uncompressed_bytes: u64,
    pub encrypted: usize,
    pub flagged: usize,
    pub findings: Vec<Finding>,
    pub notice: &'static str,
}
fn a16(b: &[u8], p: usize) -> Option<usize> {
    Some(u16::from_le_bytes(b.get(p..p + 2)?.try_into().ok()?) as usize)
}
fn a32(b: &[u8], p: usize) -> Option<usize> {
    Some(u32::from_le_bytes(b.get(p..p + 4)?.try_into().ok()?) as usize)
}
fn flags(name: &str) -> Vec<&'static str> {
    let mut r = vec![];
    let parts: Vec<_> = name.trim_end_matches('/').split(['/', '\\']).collect();
    if name.starts_with(['/', '\\']) || name.contains(':') || parts.iter().any(|x| *x == "..") {
        r.push("absolute_or_traversal")
    }
    if name.contains('\\') {
        r.push("backslash_separator")
    }
    if parts.iter().any(|x| {
        x.is_empty()
            || *x == "."
            || x.ends_with(['.', ' '])
            || x.chars().any(|c| c.is_control() || "<>:\"|?*".contains(c))
    }) {
        r.push("nonportable_name")
    }
    if parts.iter().any(|p| {
        let base = p
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end_matches(' ')
            .to_ascii_uppercase();
        matches!(base.as_str(), "CON" | "PRN" | "AUX" | "NUL")
            || base.len() == 4
                && (base.starts_with("COM") || base.starts_with("LPT"))
                && b"123456789".contains(&base.as_bytes()[3])
    }) {
        r.push("windows_reserved_name")
    }
    if name.rsplit('.').next().is_some_and(|x| {
        [
            "exe", "dll", "scr", "msi", "bat", "cmd", "ps1", "vbs", "js", "lnk", "sh",
        ]
        .contains(&x.to_ascii_lowercase().as_str())
    }) {
        r.push("executable_extension")
    }
    r
}
pub fn inspect(p: &Path, names: bool) -> Result<Report, String> {
    let (mut f, m) = fileguard::open_regular(p, MAX_FILE, true)?;
    let end = m.len();
    if end < 22 {
        return Err("Not a ZIP archive".into());
    }
    let tail_size = end.min(65_557);
    f.seek(SeekFrom::Start(end - tail_size))
        .map_err(|_| "Seek error")?;
    let mut tail = vec![0; tail_size as usize];
    f.read_exact(&mut tail).map_err(|_| "Read error")?;
    let e = (0..tail.len() - 21)
        .rev()
        .find(|&p| {
            tail.get(p..p + 4) == Some(b"PK\x05\x06")
                && a16(&tail, p + 20).map(|x| p + 22 + x) == Some(tail.len())
        })
        .ok_or("ZIP EOCD not found")?;
    let count = a16(&tail, e + 10).ok_or("Malformed EOCD")?;
    let size = a32(&tail, e + 12).ok_or("Malformed EOCD")?;
    let off = a32(&tail, e + 16).ok_or("Malformed EOCD")?;
    if a16(&tail, e + 4) != Some(0)
        || a16(&tail, e + 6) != Some(0)
        || a16(&tail, e + 8) != Some(count)
        || count > 25_000
        || size > MAX_CD
        || off as u64 + size as u64 != end - tail_size + e as u64
    {
        return Err("Unsupported ZIP64/multipart or central directory bounds".into());
    }
    f.seek(SeekFrom::Start(off as u64))
        .map_err(|_| "Seek error")?;
    let mut cd = vec![0; size];
    f.read_exact(&mut cd)
        .map_err(|_| "Central directory read error")?;
    let mut r=Report{entries:count,compressed_bytes:0,declared_uncompressed_bytes:0,encrypted:0,flagged:0,findings:vec![],notice:"Central-directory metadata only; payload bytes not decompressed or verified. Claims may be false. No guarantee of safe archive."};
    let mut pos = 0;
    let mut seen = BTreeSet::new();
    for i in 0..count {
        if cd.get(pos..pos + 4) != Some(b"PK\x01\x02") {
            return Err("Invalid central entry".into());
        }
        let h = cd.get(pos..pos + 46).ok_or("Truncated central header")?;
        let nl = a16(h, 28).unwrap();
        let extra = a16(h, 30).unwrap();
        let comment = a16(h, 32).unwrap();
        let name = cd
            .get(pos + 46..pos + 46 + nl)
            .ok_or("Truncated central name")?;
        pos = pos
            .checked_add(46 + nl + extra + comment)
            .ok_or("Overflow")?;
        if pos > cd.len() {
            return Err("Truncated entry fields".into());
        }
        let packed = a32(h, 20).unwrap();
        let un = a32(h, 24).unwrap();
        let local = a32(h, 42).unwrap();
        if packed == u32::MAX as usize
            || un == u32::MAX as usize
            || local >= off
            || a16(h, 34) != Some(0)
        {
            return Err("Unsupported entry bounds/ZIP64".into());
        }
        r.compressed_bytes += packed as u64;
        r.declared_uncompressed_bytes += un as u64;
        let text = std::str::from_utf8(name).ok();
        let mut ff = text.map(flags).unwrap_or_else(|| vec!["non_utf8_name"]);
        if let Some(n) = text {
            let key = n.replace('\\', "/").trim_end_matches('/').to_lowercase();
            if !seen.insert(key) {
                ff.push("duplicate_or_case_collision")
            }
        }
        if a16(h, 8).unwrap() & 1 != 0 {
            r.encrypted += 1;
            ff.push("encrypted_entry")
        }
        let mode = a32(h, 38).unwrap() >> 16;
        if mode & 0xf000 == 0xa000 {
            ff.push("symlink_entry")
        }
        if !matches!(a16(h, 10).unwrap(), 0 | 8) {
            ff.push("unsupported_compression")
        }
        if un > 1_000_000_000 {
            ff.push("large_declared_member")
        }
        if un > 10 * 1024 * 1024 && un as u64 > packed.max(1) as u64 * 1000 {
            ff.push("high_declared_ratio")
        }
        if !ff.is_empty() {
            r.flagged += 1;
            if r.findings.len() < 25_000 {
                r.findings.push(Finding{entry:i+1,name:if names{text.map(|n|n.chars().take(1024).map(|c|if c.is_control()||matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}'){'�'}else{c}).collect())}else{None},flags:ff})
            }
        }
    }
    if pos != cd.len() || !fileguard::unchanged(p, &f, &m, m.len()) {
        return Err("Central directory mismatch or source changed".into());
    }
    Ok(r)
}
pub fn save(path: &Path, r: &Report) -> Result<(), String> {
    fileguard::save_new(
        path,
        &serde_json::to_vec_pretty(r).map_err(|_| "JSON error")?,
    )
}

#![allow(dead_code)]
mod fileguard;
mod local;
use serde::Serialize;
use std::{io::Read, path::Path};
#[derive(Serialize, Debug)]
pub struct Summary {
    pub bytes: usize,
    pub detected_bom: &'static str,
    pub valid: bool,
    pub candidate: &'static str,
    pub decoded_chars: Option<usize>,
    pub nul_count: Option<usize>,
    pub notice: &'static str,
}
pub struct Review {
    pub summary: Summary,
    decoded: Option<String>,
}
pub fn inspect(p: &Path) -> Result<Review, String> {
    let (mut f, m) = fileguard::open_regular(p, 8 * 1024 * 1024, true)?;
    let mut b = vec![];
    (&mut f)
        .take(8 * 1024 * 1024 + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() > 8 * 1024 * 1024 || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed or too large".into());
    }
    let (bom, candidate, decoded) =
        if b.starts_with(&[0xff, 0xfe, 0, 0]) || b.starts_with(&[0, 0, 0xfe, 0xff]) {
            ("utf32", "unsupported_utf32", None)
        } else if b.starts_with(&[0xef, 0xbb, 0xbf]) {
            ("utf8", "utf8_bom", String::from_utf8(b[3..].to_vec()).ok())
        } else if b.starts_with(&[0xff, 0xfe]) || b.starts_with(&[0xfe, 0xff]) {
            let le = b[0] == 0xff;
            let data = &b[2..];
            let name = if le { "utf16le" } else { "utf16be" };
            let v = if data.len() % 2 != 0 {
                None
            } else {
                let units: Vec<u16> = data
                    .chunks_exact(2)
                    .map(|x| {
                        if le {
                            u16::from_le_bytes([x[0], x[1]])
                        } else {
                            u16::from_be_bytes([x[0], x[1]])
                        }
                    })
                    .collect();
                String::from_utf16(&units).ok()
            };
            (name, name, v)
        } else {
            ("none", "utf8_candidate", String::from_utf8(b.clone()).ok())
        };
    let r=Summary{bytes:b.len(),detected_bom:bom,valid:decoded.is_some(),candidate,decoded_chars:decoded.as_ref().map(|s|s.chars().count()),nul_count:decoded.as_ref().map(|s|s.chars().filter(|c|*c=='\0').count()),notice:"Strict decoding under BOM or UTF-8 candidate only. No-BOM validity is not proof of intended encoding. UTF-16 without BOM and other encodings are unsupported. Conversion removes BOM; visible/private contents are not redacted."};
    Ok(Review {
        summary: r,
        decoded,
    })
}
pub fn export(p: &Path, r: &Review, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit conversion confirmation required".into());
    }
    let s = r
        .decoded
        .as_ref()
        .ok_or("Input cannot be decoded strictly")?;
    fileguard::save_new(p, s.as_bytes())
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}

#![allow(dead_code)]
use crate::fileguard;
use std::{io::Read, path::Path};
pub fn read(p: &Path, max: u64) -> Result<String, String> {
    let (mut f, m) = fileguard::open_regular(p, max, true)?;
    let mut b = vec![];
    (&mut f)
        .take(max + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Read error")?;
    if b.len() as u64 > max || !fileguard::unchanged(p, &f, &m, b.len() as u64) {
        return Err("Input changed or exceeds limit".into());
    }
    String::from_utf8(b).map_err(|_| "UTF-8 required".into())
}
pub fn report<T: serde::Serialize>(p: &Path, r: &T) -> Result<(), String> {
    fileguard::save_new(
        p,
        &serde_json::to_vec_pretty(r).map_err(|_| "Report error")?,
    )
}

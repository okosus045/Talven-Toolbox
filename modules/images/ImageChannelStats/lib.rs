use image::ImageDecoder;
use serde::Serialize;
use std::{
    io::{Cursor, Read},
    path::Path,
};
#[derive(Debug, Serialize)]
pub struct Stats {
    pub width: u32,
    pub height: u32,
    pub pixels: u64,
    pub histogram_rgba: Vec<Vec<u64>>,
    pub mean_rgba: [f64; 4],
    pub transparent: u64,
    pub translucent: u64,
    pub opaque: u64,
}
pub fn stats(im: &image::RgbaImage) -> Stats {
    let mut h = vec![vec![0u64; 256]; 4];
    let mut sum = [0u64; 4];
    let (mut transparent, mut translucent, mut opaque) = (0, 0, 0);
    for p in im.pixels() {
        for c in 0..4 {
            h[c][p[c] as usize] += 1;
            sum[c] += u64::from(p[c]);
        }
        match p[3] {
            0 => transparent += 1,
            255 => opaque += 1,
            _ => translucent += 1,
        }
    }
    let pixels = u64::from(im.width()) * u64::from(im.height());
    Stats {
        width: im.width(),
        height: im.height(),
        pixels,
        histogram_rgba: h,
        mean_rgba: sum.map(|x| x as f64 / pixels.max(1) as f64),
        transparent,
        translucent,
        opaque,
    }
}
pub fn load(p: &Path) -> Result<image::RgbaImage, String> {
    let m = std::fs::symlink_metadata(p).map_err(|_| "Cannot read PNG")?;
    if !m.is_file() || m.len() > 32 * 1024 * 1024 {
        return Err("Choose regular PNG <=32 MiB".into());
    }
    let mut b = Vec::new();
    std::fs::File::open(p)
        .map_err(|_| "Cannot open")?
        .take(32 * 1024 * 1024 + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Cannot read")?;
    if b.len() > 32 * 1024 * 1024 || !b.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err("Only PNG".into());
    }
    let mut i = 8usize;
    loop {
        let hd = b.get(i..i + 8).ok_or("Malformed PNG")?;
        let n = u32::from_be_bytes(hd[..4].try_into().unwrap()) as usize;
        if &hd[4..8] == b"acTL" {
            return Err("Animated PNG unsupported".into());
        }
        i = i.checked_add(12 + n).ok_or("Malformed PNG")?;
        if i > b.len() {
            return Err("Malformed PNG".into());
        }
        if &hd[4..8] == b"IEND" {
            break;
        }
    }
    let mut r = image::ImageReader::with_format(Cursor::new(b), image::ImageFormat::Png);
    let mut l = image::Limits::default();
    l.max_image_width = Some(8192);
    l.max_image_height = Some(8192);
    l.max_alloc = Some(128 * 1024 * 1024);
    r.limits(l);
    let d = r.into_decoder().map_err(|_| "Unsupported/invalid PNG")?;
    let (w, h) = d.dimensions();
    if w == 0 || h == 0 || u64::from(w) * u64::from(h) > 24_000_000 {
        return Err("Pixel limit".into());
    }
    Ok(image::DynamicImage::from_decoder(d)
        .map_err(|_| "PNG decode failed")?
        .to_rgba8())
}

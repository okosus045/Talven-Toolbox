pub mod common;
pub mod imageinput;
use image::{GrayImage, Rgb, RgbImage};
use serde::Serialize;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub use common::load;
pub const NOTE:&str="Visual pixel differences only. Regions group adjacent occupied tiles; no semantic/legal interpretation.";
#[derive(Clone, Copy, Debug, Serialize, PartialEq, Eq)]
pub struct Region {
    pub bounds: [u32; 4],
    pub changed_pixels: u64,
    pub occupied_tiles: u32,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub version: &'static str,
    pub first_size: (u32, u32),
    pub original_second_size: (u32, u32),
    pub comparison_size: (u32, u32),
    pub alignment: &'static str,
    pub approximate: bool,
    pub threshold: u8,
    pub tile_size: u32,
    pub total_pixels: u64,
    pub changed_pixels: u64,
    pub changed_percent: f64,
    pub mean_max_channel_delta: f64,
    pub max_channel_delta: u8,
    pub region_count: usize,
    pub regions: Vec<Region>,
    pub note: &'static str,
}
pub struct Diff {
    pub first: RgbImage,
    pub second: RgbImage,
    pub heatmap: RgbImage,
    pub mask: GrayImage,
    pub report: Report,
}
fn round6(n: f64) -> f64 {
    (n * 1e6).round_ties_even() / 1e6
}
pub fn grouped_regions(
    mask: &GrayImage,
    tile: u32,
    cancel: &impl Fn() -> bool,
) -> Result<Vec<Region>> {
    if !(8..=128).contains(&tile) {
        return Err("Tile size 8–128".into());
    }
    let (w, h) = mask.dimensions();
    if w == 0 || h == 0 || w > 12000 || h > 12000 || w as u64 * h as u64 > 24_000_000 {
        return Err("Mask exceeds limits".into());
    }
    let (cols, rows) = (w.div_ceil(tile), h.div_ceil(tile));
    let mut active = vec![None::<Region>; (cols * rows) as usize];
    for (y, row) in mask.rows().enumerate() {
        if y % 8 == 0 && cancel() {
            return Err("Cancelled".into());
        }
        let y = y as u32;
        for (x, p) in row.enumerate() {
            if p.0[0] != 255 {
                continue;
            }
            let x = x as u32;
            let i = ((y / tile) * cols + x / tile) as usize;
            let r = active[i].get_or_insert(Region {
                bounds: [x, y, x + 1, y + 1],
                changed_pixels: 0,
                occupied_tiles: 1,
            });
            r.bounds = [
                r.bounds[0].min(x),
                r.bounds[1].min(y),
                r.bounds[2].max(x + 1),
                r.bounds[3].max(y + 1),
            ];
            r.changed_pixels += 1;
        }
    }
    let mut regions = vec![];
    for i in 0..active.len() {
        if i % 128 == 0 && cancel() {
            return Err("Cancelled".into());
        }
        if let Some(mut region) = active[i].take() {
            let mut pending = vec![i];
            while let Some(j) = pending.pop() {
                if region.occupied_tiles % 128 == 0 && cancel() {
                    return Err("Cancelled".into());
                }
                let (x, y) = (j as u32 % cols, j as u32 / cols);
                for yy in y.saturating_sub(1)..=(y + 1).min(rows - 1) {
                    for xx in x.saturating_sub(1)..=(x + 1).min(cols - 1) {
                        let k = (yy * cols + xx) as usize;
                        if let Some(r) = active[k].take() {
                            region.bounds = [
                                region.bounds[0].min(r.bounds[0]),
                                region.bounds[1].min(r.bounds[1]),
                                region.bounds[2].max(r.bounds[2]),
                                region.bounds[3].max(r.bounds[3]),
                            ];
                            region.changed_pixels += r.changed_pixels;
                            region.occupied_tiles += 1;
                            pending.push(k);
                        }
                    }
                }
            }
            regions.push(region)
        }
    }
    regions.sort_unstable_by_key(|r| (std::cmp::Reverse(r.changed_pixels), r.bounds));
    Ok(regions)
}
pub fn compare(
    a: RgbImage,
    mut b: RgbImage,
    threshold: u8,
    align: &str,
    tile: u32,
    cancel: &impl Fn() -> bool,
) -> Result<Diff> {
    common::bound(&a)?;
    common::bound(&b)?;
    if !(8..=128).contains(&tile) || !matches!(align, "strict" | "resize-second") {
        return Err("Invalid alignment or tile size".into());
    }
    let original = b.dimensions();
    let approximate = a.dimensions() != original;
    if cancel() {
        return Err("Cancelled".into());
    }
    if approximate {
        if align == "strict" {
            return Err("Image sizes differ; opt into approximate resize explicitly".into());
        }
        b = image::imageops::resize(
            &b,
            a.width(),
            a.height(),
            image::imageops::FilterType::Lanczos3,
        );
    }
    let mut mask = GrayImage::new(a.width(), a.height());
    let mut heat = RgbImage::new(a.width(), a.height());
    let (mut sum, mut max, mut changed) = (0u64, 0u8, 0u64);
    for (i, (((p, q), m), h)) in a
        .pixels()
        .zip(b.pixels())
        .zip(mask.pixels_mut())
        .zip(heat.pixels_mut())
        .enumerate()
    {
        if i % 16384 == 0 && cancel() {
            return Err("Cancelled".into());
        }
        let d = (0..3).map(|c| p[c].abs_diff(q[c])).max().unwrap();
        sum += d as u64;
        max = max.max(d);
        if d > threshold {
            changed += 1;
            m.0 = [255];
            *h = Rgb([
                234 + (21 * d as u16 / 255) as u8,
                92 + (117 * d as u16 / 255) as u8,
                66 + (56 * d as u16 / 255) as u8,
            ]);
        } else {
            let grey = (299 * p[0] as u32 + 587 * p[1] as u32 + 114 * p[2] as u32 + 500) / 1000;
            let grey = (grey as f64 * 0.42).round_ties_even() as u8;
            *h = Rgb([grey; 3]);
        }
    }
    let regions = grouped_regions(&mask, tile, cancel)?;
    if cancel() {
        return Err("Cancelled".into());
    }
    let total = a.width() as u64 * a.height() as u64;
    let report = Report {
        version: "0.2.0",
        first_size: a.dimensions(),
        original_second_size: original,
        comparison_size: b.dimensions(),
        alignment: if approximate {
            "resize-second"
        } else {
            "strict"
        },
        approximate,
        threshold,
        tile_size: tile,
        total_pixels: total,
        changed_pixels: changed,
        changed_percent: round6(100. * changed as f64 / total as f64),
        mean_max_channel_delta: round6(sum as f64 / total as f64),
        max_channel_delta: max,
        region_count: regions.len(),
        regions,
        note: NOTE,
    };
    Ok(Diff {
        first: a,
        second: b,
        heatmap: heat,
        mask,
        report,
    })
}
pub fn export_report(d: &Diff, path: &std::path::Path) -> Result<()> {
    use std::io::Write;
    if !path
        .extension()
        .and_then(|e| e.to_str())
        .is_some_and(|e| e.eq_ignore_ascii_case("json"))
    {
        return Err("Choose new JSON filename".into());
    }
    let bytes = serde_json::to_vec_pretty(&d.report)?;
    let mut f = common::new_file(path)?;
    f.write_all(&bytes)?;
    f.write_all(b"\n")?;
    f.sync_all()?;
    Ok(())
}
pub fn export_heatmap(d: &Diff, path: &std::path::Path) -> Result<()> {
    common::bound(&d.heatmap)?;
    common::write_png(&d.heatmap, path)
}

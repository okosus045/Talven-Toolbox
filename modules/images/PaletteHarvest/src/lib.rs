pub mod imageinput;
use serde::Serialize;
use std::{collections::BTreeMap, fs::OpenOptions, io::Write, path::Path};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub const WARNING:&str="Approximate sampled cluster shares, weighted by alpha. Edited colors retain the original cluster share; not an exact post-edit pixel count.";
#[derive(Clone, Debug, Serialize)]
pub struct Color {
    pub hex: String,
    pub weight: u64,
    pub percentage: f64,
    pub original_hex: String,
    pub edited: bool,
}
#[derive(Clone, Debug, Serialize)]
pub struct Palette {
    pub schema: u8,
    pub algorithm: &'static str,
    pub image_pixels: (u32, u32),
    pub sample_pixels: (u32, u32),
    pub included_samples: usize,
    pub excluded_samples: usize,
    pub alpha_min: u8,
    pub total_alpha_weight: u64,
    pub colors: Vec<Color>,
    pub warning: &'static str,
}
impl Palette {
    pub fn edit(&mut self, i: usize, hex: &str) -> Result<()> {
        if hex.len() != 7
            || !hex.starts_with('#')
            || !hex.as_bytes()[1..].iter().all(u8::is_ascii_hexdigit)
        {
            return Err("Use #RRGGBB".into());
        }
        let c = self.colors.get_mut(i).ok_or("Unknown swatch")?;
        c.hex = hex.to_uppercase();
        c.edited = c.hex != c.original_hex;
        Ok(())
    }
}
type Entry = ([u8; 3], u64);
fn ranges(b: &[Entry]) -> [u64; 3] {
    std::array::from_fn(|c| {
        (b.iter().map(|x| x.0[c]).max().unwrap() - b.iter().map(|x| x.0[c]).min().unwrap()) as u64
    })
}
fn weight(b: &[Entry]) -> u64 {
    b.iter().map(|x| x.1).sum()
}
pub fn dims(w: u32, h: u32) -> (u32, u32) {
    if w as u64 * h as u64 <= 65536 {
        return (w, h);
    }
    let r = (65536. / (w as f64 * h as f64)).sqrt();
    let mut a = (w as f64 * r).floor().max(1.) as u32;
    let mut b = (h as f64 * r).floor().max(1.) as u32;
    if a * b > 65536 {
        if a >= b {
            a = 65536 / b
        } else {
            b = 65536 / a
        }
    }
    (a, b)
}
pub fn quantize(
    pixels: impl IntoIterator<Item = [u8; 4]>,
    count: usize,
    alpha: u8,
    size: (u32, u32),
    sample: (u32, u32),
) -> Result<Palette> {
    if !(1..=24).contains(&count) || alpha == 0 {
        return Err("Colors 1–24, alpha 1–255".into());
    }
    let mut hist = BTreeMap::new();
    let (mut included, mut excluded) = (0, 0);
    for (i, [r, g, b, a]) in pixels.into_iter().enumerate() {
        if i >= 65536 {
            return Err("Sample limit".into());
        }
        if a < alpha {
            excluded += 1
        } else {
            included += 1;
            *hist.entry([r, g, b]).or_insert(0u64) += a as u64;
        }
    }
    if hist.is_empty() {
        return Err("No visible sampled pixels meet the alpha threshold".into());
    }
    let mut boxes = vec![hist.into_iter().collect::<Vec<_>>()];
    let total = weight(&boxes[0]);
    while boxes.len() < count {
        let best = boxes
            .iter()
            .enumerate()
            .filter(|(_, b)| b.len() > 1)
            .max_by_key(|(i, b)| {
                let s = *ranges(b).iter().max().unwrap();
                let w = weight(b);
                (s * w, s, w, std::cmp::Reverse(*i))
            })
            .map(|(i, _)| i);
        let Some(i) = best else { break };
        let b = &mut boxes[i];
        let rs = ranges(b);
        let axis = (0..3)
            .max_by_key(|c| (rs[*c], std::cmp::Reverse(*c)))
            .unwrap();
        b.sort_by_key(|e| (e.0[axis], e.0));
        let t = weight(b) as i64;
        let mut cum = 0i64;
        let mut best = (i64::MAX, 1);
        for (j, e) in b.iter().take(b.len() - 1).enumerate() {
            cum += e.1 as i64;
            let d = (t - 2 * cum).abs();
            if d < best.0 {
                best = (d, j + 1)
            }
        }
        let right = b.split_off(best.1);
        boxes.insert(i + 1, right);
    }
    let mut merged = BTreeMap::new();
    for b in boxes {
        let w = weight(&b);
        let rgb: [u64; 3] = std::array::from_fn(|c| {
            (b.iter().map(|e| e.0[c] as u64 * e.1).sum::<u64>() + w / 2) / w
        });
        *merged
            .entry(format!("#{:02X}{:02X}{:02X}", rgb[0], rgb[1], rgb[2]))
            .or_insert(0u64) += w;
    }
    let mut colors: Vec<_> = merged
        .into_iter()
        .map(|(hex, weight)| Color {
            original_hex: hex.clone(),
            hex,
            weight,
            percentage: 100. * weight as f64 / total as f64,
            edited: false,
        })
        .collect();
    colors.sort_by_key(|c| (std::cmp::Reverse(c.weight), c.hex.clone()));
    Ok(Palette {
        schema: 1,
        algorithm: "deterministic alpha-weighted RGB median cut",
        image_pixels: size,
        sample_pixels: sample,
        included_samples: included,
        excluded_samples: excluded,
        alpha_min: alpha,
        total_alpha_weight: total,
        colors,
        warning: WARNING,
    })
}
pub fn harvest(im: &image::DynamicImage, count: usize, alpha: u8) -> Result<Palette> {
    use image::GenericImageView;
    let (w, h) = im.dimensions();
    let (a, b) = dims(w, h);
    let pixels = (0..b).flat_map(|y| {
        (0..a).map(move |x| {
            im.get_pixel(
                (((2 * x + 1) as u64 * w as u64) / (2 * a) as u64) as u32,
                (((2 * y + 1) as u64 * h as u64) / (2 * b) as u64) as u32,
            )
            .0
        })
    });
    quantize(pixels, count, alpha, (w, h), (a, b))
}
pub fn load(path: &Path) -> Result<image::DynamicImage> {
    Ok(imageinput::open_image(path, 256 * 1024 * 1024, 60_000_000, 30_000, false)?.image)
}
pub fn svg(p: &Palette) -> Vec<u8> {
    let h = (72 * p.colors.len() + 32).max(120);
    let mut s=format!("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"800\" height=\"{h}\" viewBox=\"0 0 800 {h}\">\n<rect width=\"100%\" height=\"100%\" fill=\"#ffffff\"/>\n");
    for (i, c) in p.colors.iter().enumerate() {
        let y = 16 + i * 72;
        s.push_str(&format!("<rect x=\"16\" y=\"{y}\" width=\"238\" height=\"58\" rx=\"4\" fill=\"{}\"/><text x=\"275\" y=\"{}\" font-family=\"sans-serif\" font-size=\"21\" fill=\"#222222\">{} · {:.2}%</text>\n",c.hex,y+36,c.hex,c.percentage));
    }
    s.push_str("</svg>\n");
    s.into_bytes()
}
pub fn ase(p: &Palette) -> Vec<u8> {
    let mut o = b"ASEF\0\x01\0\0".to_vec();
    o.extend((p.colors.len() as u32).to_be_bytes());
    for c in &p.colors {
        let mut b = 8u16.to_be_bytes().to_vec();
        for x in c.hex.encode_utf16().chain([0]) {
            b.extend(x.to_be_bytes());
        }
        b.extend(b"RGB ");
        for i in [1, 3, 5] {
            let x = u8::from_str_radix(&c.hex[i..i + 2], 16).unwrap();
            b.extend((x as f32 / 255.).to_be_bytes());
        }
        b.extend(2u16.to_be_bytes());
        o.extend(1u16.to_be_bytes());
        o.extend((b.len() as u32).to_be_bytes());
        o.extend(b);
    }
    o
}
pub fn save(p: &Palette, path: &Path) -> Result<()> {
    let data = match path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("")
        .to_ascii_lowercase()
        .as_str()
    {
        "json" => format!("{}\n", serde_json::to_string_pretty(p)?).into_bytes(),
        "svg" => svg(p),
        "ase" => ase(p),
        _ => return Err("Export .json, .svg or .ase".into()),
    };
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(path)?;
    f.write_all(&data)?;
    f.sync_all()?;
    Ok(())
}

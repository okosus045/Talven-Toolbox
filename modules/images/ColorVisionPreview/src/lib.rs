pub mod common;
pub mod imageinput;
use image::{Rgb, RgbImage};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub use common::{load, write_png};
pub const MODES: [&str; 3] = ["protan", "deutan", "tritan"];
pub const WARNING:&str="Design visualization only; not a medical test, exact individual view or proof of accessibility.";
// Published numerical endpoints: Machado, Oliveira & Fernandes (2009), DOI 10.1109/TVCG.2009.113.
// Linear interpolation with identity, not the complete severity model.
pub fn matrix(mode: &str, amount: u8) -> Result<[[f64; 3]; 3]> {
    if amount > 100 {
        return Err("Amount must be 0–100".into());
    }
    let m = match mode {
        "protan" => [
            [0.152286, 1.052583, -0.204868],
            [0.114503, 0.786281, 0.099216],
            [-0.003882, -0.048116, 1.051998],
        ],
        "deutan" => [
            [0.367322, 0.860646, -0.227968],
            [0.280085, 0.672501, 0.047413],
            [-0.011820, 0.042940, 0.968881],
        ],
        "tritan" => [
            [1.255528, -0.076749, -0.178779],
            [-0.078411, 0.930809, 0.147602],
            [0.004733, 0.691367, 0.303900],
        ],
        _ => return Err("Choose protan, deutan or tritan".into()),
    };
    let a = amount as f64 / 100.;
    Ok(std::array::from_fn(|i| {
        std::array::from_fn(|j| (1. - a) * (if i == j { 1. } else { 0. }) + a * m[i][j])
    }))
}
pub fn decode(v: f64) -> f64 {
    if v <= 0.04045 {
        v / 12.92
    } else {
        ((v + 0.055) / 1.055).powf(2.4)
    }
}
pub fn encode(v: f64) -> u8 {
    let v = v.clamp(0., 1.);
    let g = if v <= 0.0031308 {
        12.92 * v
    } else {
        1.055 * v.powf(1. / 2.4) - 0.055
    };
    (g * 255. + 0.5).floor().clamp(0., 255.) as u8
}
fn map(v: [u8; 3], m: &[[f64; 3]; 3], lut: &[f64; 256]) -> [u8; 3] {
    let [r, g, b] = v.map(|c| lut[c as usize]);
    std::array::from_fn(|i| encode(m[i][0] * r + m[i][1] * g + m[i][2] * b))
}
pub fn transform_color(v: [u8; 3], mode: &str, amount: u8) -> Result<[u8; 3]> {
    let m = matrix(mode, amount)?;
    if amount == 0 {
        return Ok(v);
    }
    let lut = std::array::from_fn(|i| decode(i as f64 / 255.));
    Ok(map(v, &m, &lut))
}
pub fn simulate(
    im: &RgbImage,
    mode: &str,
    amount: u8,
    cancel: &impl Fn() -> bool,
) -> Result<RgbImage> {
    common::bound(im)?;
    let m = matrix(mode, amount)?;
    if cancel() {
        return Err("Cancelled".into());
    }
    if amount == 0 {
        return Ok(im.clone());
    }
    let lut = std::array::from_fn(|i| decode(i as f64 / 255.));
    let mut out = RgbImage::new(im.width(), im.height());
    for (i, (a, b)) in im.pixels().zip(out.pixels_mut()).enumerate() {
        if i % 16384 == 0 && cancel() {
            return Err("Cancelled".into());
        }
        *b = Rgb(map(a.0, &m, &lut))
    }
    if cancel() {
        return Err("Cancelled".into());
    }
    Ok(out)
}
pub fn export(im: &RgbImage, path: &std::path::Path) -> Result<()> {
    common::bound(im)?;
    write_png(im, path)
}

mod input;
use image::{GenericImage, ImageEncoder, Rgb, RgbImage};
use serde::Serialize;
use std::{fs::OpenOptions, path::Path};
pub type Result<T> = std::result::Result<T, String>;
pub fn size(w: u32, h: u32) -> Result<()> {
    if w == 0 || h == 0 || w > 16384 || h > 16384 || u64::from(w) * u64::from(h) > 24_000_000 {
        Err("Dimensions must be positive, <=16384 each, <=24 megapixels".into())
    } else {
        Ok(())
    }
}
fn round_div(n: u64, d: u64) -> u32 {
    ((2 * n + d) / (2 * d)) as u32
}
fn bounded_fit(w: u32, h: u32, rw: u32, rh: u32) -> (u32, u32) {
    if u64::from(w) * u64::from(rh) > u64::from(h) * u64::from(rw) {
        (
            round_div(u64::from(h) * u64::from(rw), rh.into()).clamp(1, w),
            h,
        )
    } else {
        (
            w,
            round_div(u64::from(w) * u64::from(rh), rw.into()).clamp(1, h),
        )
    }
}
#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct Plan {
    pub mode: String,
    pub source: (u32, u32),
    pub output: (u32, u32),
    pub crop: [u32; 4],
    pub placement: [u32; 4],
    pub scale_x: f64,
    pub scale_y: f64,
    pub exact_aspect: bool,
}
pub fn plan(w: u32, h: u32, ow: u32, oh: u32, mode: &str, fx: f64, fy: f64) -> Result<Plan> {
    size(w, h)?;
    size(ow, oh)?;
    if !(0. ..=1.).contains(&fx) || !(0. ..=1.).contains(&fy) {
        return Err("Focal position must be within 0..1".into());
    }
    let (crop, placement, sx, sy, exact) = match mode {
        "crop" => {
            let (cw, ch) = bounded_fit(w, h, ow, oh);
            let x = (fx * w as f64 - cw as f64 / 2. + 0.5)
                .floor()
                .clamp(0., (w - cw) as f64) as u32;
            let y = (fy * h as f64 - ch as f64 / 2. + 0.5)
                .floor()
                .clamp(0., (h - ch) as f64) as u32;
            (
                [x, y, x + cw, y + ch],
                [0, 0, ow, oh],
                ow as f64 / cw as f64,
                oh as f64 / ch as f64,
                u64::from(cw) * u64::from(oh) == u64::from(ch) * u64::from(ow),
            )
        }
        "letterbox" => {
            let (pw, ph) = bounded_fit(ow, oh, w, h);
            let x = (ow - pw) / 2;
            let y = (oh - ph) / 2;
            (
                [0, 0, w, h],
                [x, y, x + pw, y + ph],
                pw as f64 / w as f64,
                ph as f64 / h as f64,
                u64::from(pw) * u64::from(h) == u64::from(ph) * u64::from(w),
            )
        }
        _ => return Err("Mode must be crop or letterbox".into()),
    };
    Ok(Plan {
        mode: mode.into(),
        source: (w, h),
        output: (ow, oh),
        crop,
        placement,
        scale_x: sx,
        scale_y: sy,
        exact_aspect: exact,
    })
}
pub fn read_still(p: &Path) -> Result<RgbImage> {
    let l = input::load(p, 32 * 1024 * 1024, 24_000_000, true, true)?;
    size(l.dimensions.0, l.dimensions.1)?;
    let rgba = l.image.unwrap().to_rgba8();
    Ok(RgbImage::from_fn(rgba.width(), rgba.height(), |x, y| {
        let a = rgba.get_pixel(x, y).0;
        Rgb([
            (u16::from(a[0]) * u16::from(a[3]) + 127).div_euclid(255) as u8,
            (u16::from(a[1]) * u16::from(a[3]) + 127).div_euclid(255) as u8,
            (u16::from(a[2]) * u16::from(a[3]) + 127).div_euclid(255) as u8,
        ])
    }))
}
pub fn render(image: &RgbImage, p: &Plan) -> Result<RgbImage> {
    if image.dimensions() != p.source {
        return Err("Source dimensions changed".into());
    }
    size(p.output.0, p.output.1)?;
    let [l, t, r, b] = p.crop;
    let [x, y, u, v] = p.placement;
    if !(l < r
        && t < b
        && r <= p.source.0
        && b <= p.source.1
        && x < u
        && y < v
        && u <= p.output.0
        && v <= p.output.1)
    {
        return Err("Invalid rectangle".into());
    }
    let mut out = RgbImage::new(p.output.0, p.output.1);
    let cropped = image::imageops::crop_imm(image, l, t, r - l, b - t).to_image();
    let im = image::imageops::resize(
        &cropped,
        u - x,
        v - y,
        image::imageops::FilterType::Lanczos3,
    );
    out.copy_from(&im, x, y).map_err(|e| e.to_string())?;
    Ok(out)
}
pub fn export(im: &RgbImage, p: &Plan, path: &Path) -> Result<()> {
    if !path
        .extension()
        .is_some_and(|x| x.eq_ignore_ascii_case("png"))
    {
        return Err("Choose a new PNG file".into());
    }
    let out = render(im, p)?;
    let f = OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(path)
        .map_err(|e| e.to_string())?;
    image::codecs::png::PngEncoder::new(f)
        .write_image(
            out.as_raw(),
            out.width(),
            out.height(),
            image::ExtendedColorType::Rgb8,
        )
        .map_err(|e| e.to_string())
}

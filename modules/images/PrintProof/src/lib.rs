mod imageinput;
use image::{RgbImage, RgbaImage};
use serde::Serialize;
use std::{fs::OpenOptions, io::Write, path::Path};
pub type Result<T> = std::result::Result<T, String>;
pub const PAPERS: [(&str, f64, f64); 7] = [
    ("A3", 297., 420.),
    ("A4", 210., 297.),
    ("A5", 148., 210.),
    ("Letter", 215.9, 279.4),
    ("Legal", 215.9, 355.6),
    ("4x6", 101.6, 152.4),
    ("5x7", 127., 177.8),
];
#[derive(Clone, Copy, Debug, Serialize)]
pub struct Rect {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
}
impl Rect {
    fn intersect(self, other: Self) -> Self {
        let x = self.x.max(other.x);
        let y = self.y.max(other.y);
        let right = (self.x + self.w).min(other.x + other.w);
        let bottom = (self.y + self.h).min(other.y + other.h);
        Self {
            x,
            y,
            w: (right - x).max(0.),
            h: (bottom - y).max(0.),
        }
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Layout {
    pub pixels: (u32, u32),
    pub size: String,
    pub orientation: String,
    pub mode: String,
    pub paper: Rect,
    pub printable: Rect,
    pub image: Rect,
    pub visible: Rect,
    pub margins: [f64; 4],
    pub effective_dpi: f64,
    pub source_dpi: f64,
    pub scale_percent: f64,
    pub retained_percent: f64,
    pub source_box: [f64; 4],
    pub warnings: Vec<String>,
}
#[derive(Clone, Debug)]
pub struct Options {
    pub paper: String,
    pub orientation: String,
    pub mode: String,
    pub margins: [f64; 4],
    pub source_dpi: f64,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            paper: "A4".into(),
            orientation: "portrait".into(),
            mode: "fit".into(),
            margins: [5.; 4],
            source_dpi: 300.,
        }
    }
}
pub fn compute(width: u32, height: u32, o: &Options) -> Result<Layout> {
    if width == 0 || height == 0 || width > 1_000_000 || height > 1_000_000 {
        return Err("Pixel dimensions must be positive integers, maximum 1,000,000 each".into());
    }
    let (_, mut pw, mut ph) = PAPERS
        .iter()
        .find(|p| p.0 == o.paper)
        .copied()
        .ok_or("Unknown paper size")?;
    if !matches!(o.orientation.as_str(), "portrait" | "landscape")
        || !matches!(o.mode.as_str(), "fit" | "fill" | "actual")
    {
        return Err("Unknown orientation or mode".into());
    }
    if !o.margins.iter().all(|n| n.is_finite() && *n >= 0.) {
        return Err("Margins must be four finite nonnegative millimeter values".into());
    }
    if !(1.0..=10_000.).contains(&o.source_dpi) {
        return Err("Source DPI must be between 1 and 10000".into());
    }
    if o.orientation == "landscape" {
        std::mem::swap(&mut pw, &mut ph);
    }
    let [top, right, bottom, left] = o.margins;
    let inner = Rect {
        x: left,
        y: top,
        w: pw - left - right,
        h: ph - top - bottom,
    };
    if inner.w <= 0. || inner.h <= 0. {
        return Err("Margins leave no printable area".into());
    }
    let (w, h) = (width as f64, height as f64);
    let mm_px = match o.mode.as_str() {
        "fit" => (inner.w / w).min(inner.h / h),
        "fill" => (inner.w / w).max(inner.h / h),
        _ => 25.4 / o.source_dpi,
    };
    if !mm_px.is_finite() || mm_px <= 0. {
        return Err("Invalid physical scale".into());
    }
    let (iw, ih) = (w * mm_px, h * mm_px);
    let image = Rect {
        x: inner.x + (inner.w - iw) / 2.,
        y: inner.y + (inner.h - ih) / 2.,
        w: iw,
        h: ih,
    };
    let visible = image.intersect(inner);
    let source_box = [
        ((visible.x - image.x) / mm_px).max(0.),
        ((visible.y - image.y) / mm_px).max(0.),
        ((visible.x + visible.w - image.x) / mm_px).min(w),
        ((visible.y + visible.h - image.y) / mm_px).min(h),
    ];
    let retained = (visible.w * visible.h / (iw * ih) * 100.).clamp(0., 100.);
    let dpi = 25.4 / mm_px;
    let scale = o.source_dpi / dpi * 100.;
    let mut warnings = vec![];
    if retained < 99.999 {
        warnings.push("Image is cropped by the chosen printable area.".into());
    }
    if dpi < 150. {
        warnings
            .push("Effective resolution is below 150 DPI; printed detail may appear soft.".into());
    } else if dpi < 300. {
        warnings.push("Effective resolution is below 300 DPI.".into());
    }
    if scale > 100.01 {
        warnings.push("Image is physically enlarged relative to the selected source DPI.".into());
    }
    if o.margins.contains(&0.) {
        warnings.push("Zero margin assumes borderless printing support; this is not calibrated to a real printer.".into());
    }
    if ![iw, ih, retained, dpi, scale].iter().all(|v| v.is_finite()) {
        return Err("Geometry exceeds numeric bounds".into());
    }
    Ok(Layout {
        pixels: (width, height),
        size: o.paper.clone(),
        orientation: o.orientation.clone(),
        mode: o.mode.clone(),
        paper: Rect {
            x: 0.,
            y: 0.,
            w: pw,
            h: ph,
        },
        printable: inner,
        image,
        visible,
        margins: o.margins,
        effective_dpi: dpi,
        source_dpi: o.source_dpi,
        scale_percent: scale,
        retained_percent: retained,
        source_box,
        warnings,
    })
}
pub fn describe(l: &Layout) -> String {
    let mut s=format!("{} / {} / {}\nPaper: {:.2} × {:.2} mm\nPrintable: {:.2} × {:.2} mm\nImage scale: {:.2} × {:.2} mm ({:.1}%)\nVisible: {:.2} × {:.2} mm ({:.2}% image area)\nEffective DPI: {:.1} (source assumption: {:.1})\n",l.size,l.orientation,l.mode,l.paper.w,l.paper.h,l.printable.w,l.printable.h,l.image.w,l.image.h,l.scale_percent,l.visible.w,l.visible.h,l.retained_percent,l.effective_dpi,l.source_dpi);
    for w in &l.warnings {
        s.push_str(&format!("! {w}\n"));
    }
    s.push_str("Computed plan only. Printer margins, drivers, color and physical scaling are not calibrated.\n");
    s
}
pub fn open_image(path: &Path) -> Result<RgbaImage> {
    Ok(
        imageinput::open_image(path, 256 * 1024 * 1024, 60_000_000, 30_000, false)?
            .image
            .into_rgba8(),
    )
}
fn pix(v: f64, f: f64) -> i32 {
    (v * f).round_ties_even() as i32
}
pub fn render_page(image: &RgbaImage, l: &Layout, dpi: u32, overlay: bool) -> Result<RgbImage> {
    if !(36..=144).contains(&dpi) {
        return Err("Preview raster DPI must be 36–144".into());
    }
    if image.dimensions() != l.pixels {
        return Err("Image dimensions do not match layout".into());
    }
    let factor = dpi as f64 / 25.4;
    let pw = pix(l.paper.w, factor).max(1) as u32;
    let ph = pix(l.paper.h, factor).max(1) as u32;
    if pw as u64 * ph as u64 > 10_000_000 {
        return Err("Rendered preview exceeds safe pixel limit".into());
    }
    let mut page = RgbImage::from_pixel(pw, ph, image::Rgb([255; 3]));
    let v = l.visible;
    let x0 = pix(v.x, factor).clamp(0, pw as i32);
    let y0 = pix(v.y, factor).clamp(0, ph as i32);
    let x1 = pix(v.x + v.w, factor).clamp(0, pw as i32);
    let y1 = pix(v.y + v.h, factor).clamp(0, ph as i32);
    let [left, top, right, bottom] = l.source_box;
    let (max_x, max_y) = ((image.width() - 1) as f64, (image.height() - 1) as f64);
    if x1 > x0 && y1 > y0 {
        // Bilinear sampling from fractional source coordinates, composite alpha onto white without allocating off-paper raster.
        for y in y0..y1 {
            let sy = (top + ((y - y0) as f64 + 0.5) * (bottom - top) / (y1 - y0) as f64 - 0.5)
                .clamp(0., max_y);
            let ya = sy.floor() as u32;
            let yb = (ya + 1).min(image.height() - 1);
            let dy = sy - ya as f64;
            for x in x0..x1 {
                let sx = (left + ((x - x0) as f64 + 0.5) * (right - left) / (x1 - x0) as f64 - 0.5)
                    .clamp(0., max_x);
                let xa = sx.floor() as u32;
                let xb = (xa + 1).min(image.width() - 1);
                let dx = sx - xa as f64;
                let weights = [
                    (xa, ya, (1. - dx) * (1. - dy)),
                    (xb, ya, dx * (1. - dy)),
                    (xa, yb, (1. - dx) * dy),
                    (xb, yb, dx * dy),
                ];
                let mut rgb = [0.; 3];
                for (xx, yy, weight) in weights {
                    let p = image.get_pixel(xx, yy).0;
                    let a = p[3] as f64 / 255.;
                    for k in 0..3 {
                        rgb[k] += weight * (p[k] as f64 * a + 255. * (1. - a));
                    }
                }
                page.put_pixel(
                    x as u32,
                    y as u32,
                    image::Rgb(rgb.map(|n| n.round().clamp(0., 255.) as u8)),
                );
            }
        }
    }
    if overlay {
        let r = l.printable;
        let bx0 = pix(r.x, factor).clamp(0, pw as i32 - 1);
        let by0 = pix(r.y, factor).clamp(0, ph as i32 - 1);
        let bx1 = (pix(r.x + r.w, factor) - 1).clamp(0, pw as i32 - 1);
        let by1 = (pix(r.y + r.h, factor) - 1).clamp(0, ph as i32 - 1);
        let color = image::Rgb(if l.retained_percent < 99.999 {
            [208, 74, 66]
        } else {
            [100, 135, 167]
        });
        for x in bx0..=bx1 {
            if (x - bx0) % 9 < 5 {
                page.put_pixel(x as u32, by0 as u32, color);
                page.put_pixel(x as u32, by1 as u32, color);
            }
        }
        for y in by0..=by1 {
            if (y - by0) % 9 < 5 {
                page.put_pixel(bx0 as u32, y as u32, color);
                page.put_pixel(bx1 as u32, y as u32, color);
            }
        }
    }
    Ok(page)
}
pub fn png_bytes(page: &RgbImage, dpi: u32) -> Result<Vec<u8>> {
    let mut out = vec![];
    {
        let mut encoder = png::Encoder::new(&mut out, page.width(), page.height());
        encoder.set_color(png::ColorType::Rgb);
        encoder.set_depth(png::BitDepth::Eight);
        let ppm = (dpi as f64 / 0.0254).round_ties_even() as u32;
        encoder.set_pixel_dims(Some(png::PixelDimensions {
            xppu: ppm,
            yppu: ppm,
            unit: png::Unit::Meter,
        }));
        let mut writer = encoder.write_header().map_err(|e| e.to_string())?;
        writer
            .write_image_data(page.as_raw())
            .map_err(|e| e.to_string())?;
    }
    Ok(out)
}
pub fn export_png(
    image: &RgbaImage,
    l: &Layout,
    path: &Path,
    dpi: u32,
    overlay: bool,
) -> Result<()> {
    let bytes = png_bytes(&render_page(image, l, dpi, overlay)?, dpi)?;
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new preview; existing files are not overwritten")?;
    f.write_all(&bytes)
        .map_err(|_| "Incomplete output; new partial file may remain".into())
}

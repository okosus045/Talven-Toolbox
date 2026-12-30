use ab_glyph::{point, Font, FontArc, OutlinedGlyph, PxScale, ScaleFont};
use serde::Serialize;
use std::{
    fs::{self, OpenOptions},
    io::Write,
    path::{Path, PathBuf},
};
use unicode_width::UnicodeWidthChar;
pub type Result<T> = std::result::Result<T, String>;
pub const MAX_LABELS: usize = 300;
pub const MAX_CHARS: usize = 1000;
#[derive(Clone, Debug, PartialEq)]
pub struct Layout {
    pub paper: String,
    pub rows: usize,
    pub columns: usize,
    pub margin_mm: f64,
    pub gap_mm: f64,
    pub padding_mm: f64,
    pub font_pt: f64,
    pub dpi: u32,
}
impl Default for Layout {
    fn default() -> Self {
        Self {
            paper: "A4".into(),
            rows: 8,
            columns: 3,
            margin_mm: 10.,
            gap_mm: 2.,
            padding_mm: 2.,
            font_pt: 12.,
            dpi: 300,
        }
    }
}
impl Layout {
    pub fn geometry(&self) -> Result<(f64, f64, f64, f64)> {
        let (w, h) = match self.paper.as_str() {
            "A4" => (210., 297.),
            "Letter" => (215.9, 279.4),
            _ => return Err("Choose A4 or Letter".into()),
        };
        if !(1..=100).contains(&self.rows)
            || !(1..=100).contains(&self.columns)
            || self.rows * self.columns > MAX_LABELS
        {
            return Err("Rows/columns must be positive and total cells at most 300".into());
        }
        if ![self.margin_mm, self.gap_mm, self.padding_mm, self.font_pt]
            .iter()
            .all(|x| x.is_finite())
            || self.margin_mm < 0.
            || self.gap_mm < 0.
            || self.padding_mm < 0.
            || !(4.0..=72.).contains(&self.font_pt)
        {
            return Err("Finite nonnegative margins/gaps/padding and 4–72 pt font required".into());
        }
        if !(72..=300).contains(&self.dpi) {
            return Err("DPI must be 72–300".into());
        }
        let cw = (w - 2. * self.margin_mm - (self.columns - 1) as f64 * self.gap_mm)
            / self.columns as f64;
        let ch =
            (h - 2. * self.margin_mm - (self.rows - 1) as f64 * self.gap_mm) / self.rows as f64;
        if cw - 2. * self.padding_mm <= 0. || ch - 2. * self.padding_mm <= 0. {
            return Err("Margins/gaps/padding leave no printable space".into());
        }
        Ok((w, h, cw, ch))
    }
    pub fn cell(&self, i: usize) -> Result<(f64, f64, f64, f64)> {
        let (_, _, cw, ch) = self.geometry()?;
        let row = i / self.columns;
        let col = i % self.columns;
        Ok((
            self.margin_mm + col as f64 * (cw + self.gap_mm),
            self.margin_mm + row as f64 * (ch + self.gap_mm),
            cw,
            ch,
        ))
    }
}
pub fn validate_labels(labels: &[String]) -> Result<Vec<String>> {
    if labels.len() > MAX_LABELS {
        return Err("At most 300 labels".into());
    }
    labels
        .iter()
        .map(|s| {
            if s.chars().count() > MAX_CHARS {
                return Err("At most 1000 characters per label".into());
            }
            if s.chars().any(|c| {
                (c < ' ' && !matches!(c, '\t' | '\r' | '\n'))
                    || matches!(c, '\u{fffe}' | '\u{ffff}')
            }) {
                return Err("Unsupported control or invalid XML character".into());
            }
            Ok(s.replace('\t', "    ").replace(['\r', '\n'], " "))
        })
        .collect()
}
struct LocalFont {
    font: FontArc,
    family: &'static str,
}
fn local_font() -> Option<LocalFont> {
    // Explicit, known system font locations. No source font or network lookup.
    let win = std::env::var_os("WINDIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("C:/Windows"))
        .join("Fonts");
    let candidates = [
        (
            PathBuf::from("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            "DejaVu Sans",
        ),
        (
            PathBuf::from("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"),
            "DejaVu Sans",
        ),
        (
            PathBuf::from("/usr/share/fonts/TTF/DejaVuSans.ttf"),
            "DejaVu Sans",
        ),
        (win.join("segoeui.ttf"), "Segoe UI"),
        (win.join("arial.ttf"), "Arial"),
        (
            PathBuf::from("/System/Library/Fonts/Supplemental/Arial.ttf"),
            "Arial",
        ),
    ];
    for (path, family) in candidates {
        if fs::metadata(&path).is_ok_and(|m| m.is_file() && m.len() <= 16 * 1024 * 1024) {
            if let Ok(bytes) = fs::read(path) {
                if let Ok(font) = FontArc::try_from_vec(bytes) {
                    return Some(LocalFont { font, family });
                }
            }
        }
    }
    None
}
struct Text {
    glyphs: Vec<OutlinedGlyph>,
    bounds: (f32, f32, f32, f32),
}
fn shape(font: &FontArc, label: &str, px: f32) -> Text {
    let scale = PxScale::from(
        px.max(1.) * font.height_unscaled() / font.units_per_em().unwrap_or(font.height_unscaled()),
    );
    let scaled = font.as_scaled(scale);
    let mut cursor = 0.;
    let mut prev = None;
    let mut glyphs = vec![];
    let mut minx = 0f32;
    let mut maxx = 0f32;
    let mut miny = 0f32;
    let mut maxy = 0f32;
    let mut first = true;
    for c in label.chars() {
        let id = scaled.glyph_id(c);
        if let Some(p) = prev {
            cursor += scaled.kern(p, id);
        }
        let glyph = id.with_scale_and_position(scale, point(cursor, 0.));
        if let Some(outlined) = font.outline_glyph(glyph) {
            let b = outlined.px_bounds();
            minx = minx.min(b.min.x);
            maxx = maxx.max(b.max.x);
            if first {
                miny = b.min.y;
                maxy = b.max.y;
                first = false;
            } else {
                miny = miny.min(b.min.y);
                maxy = maxy.max(b.max.y);
            }
            glyphs.push(outlined);
        }
        cursor += scaled.h_advance(id);
        prev = Some(id);
        maxx = maxx.max(cursor);
    }
    Text {
        glyphs,
        bounds: (minx, miny, maxx, maxy),
    }
}
fn measure(layout: &Layout, label: &str, font: Option<&LocalFont>) -> (f64, f64) {
    if let Some(f) = font {
        let px = (layout.font_pt * layout.dpi as f64 / 72.)
            .round_ties_even()
            .max(1.) as f32;
        let t = shape(&f.font, label, px);
        (
            (t.bounds.2 - t.bounds.0) as f64 * 25.4 / layout.dpi as f64,
            (t.bounds.3 - t.bounds.1) as f64 * 25.4 / layout.dpi as f64,
        )
    } else {
        let em = layout.font_pt * 25.4 / 72.;
        let w = label
            .chars()
            .map(|c| match c.width().unwrap_or(1) {
                0 => 0.,
                2 => 1.15,
                _ => 1.,
            })
            .sum::<f64>()
            * em;
        (w, em * 1.3)
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub paper: String,
    pub width_mm: f64,
    pub height_mm: f64,
    pub cell_width_mm: f64,
    pub cell_height_mm: f64,
    pub capacity: usize,
    pub label_count: usize,
    pub extra_labels: usize,
    pub overflow_labels: Vec<usize>,
    pub measurement: String,
}
fn assess_with(layout: &Layout, labels: &[String], font: Option<&LocalFont>) -> Result<Report> {
    let (w, h, cw, ch) = layout.geometry()?;
    let mut overflow = vec![];
    for (i, s) in labels.iter().enumerate() {
        let (tw, th) = measure(layout, s, font);
        if tw > cw - 2. * layout.padding_mm || th > ch - 2. * layout.padding_mm {
            overflow.push(i + 1);
        }
    }
    Ok(Report {
        paper: layout.paper.clone(),
        width_mm: w,
        height_mm: h,
        cell_width_mm: cw,
        cell_height_mm: ch,
        capacity: layout.rows * layout.columns,
        label_count: labels.len(),
        extra_labels: labels.len().saturating_sub(layout.rows * layout.columns),
        overflow_labels: overflow,
        measurement: if font.is_some() {
            "ab_glyph system font metrics; actual SVG/viewer fonts may differ"
        } else {
            "Conservative width estimate; actual fonts may differ"
        }
        .into(),
    })
}
pub fn assess(layout: &Layout, labels: &[String]) -> Result<Report> {
    let labels = validate_labels(labels)?;
    let f = local_font();
    assess_with(layout, &labels, f.as_ref())
}
fn checked(
    layout: &Layout,
    labels: &[String],
    allow_overflow: bool,
    font: Option<&LocalFont>,
) -> Result<Vec<String>> {
    let labels = validate_labels(labels)?;
    let r = assess_with(layout, &labels, font)?;
    if r.extra_labels > 0 {
        return Err("More labels than sheet cells; change geometry or reduce labels".into());
    }
    if !r.overflow_labels.is_empty() && !allow_overflow {
        return Err("Some text may not fit. Adjust layout or explicitly allow clipping.".into());
    }
    Ok(labels)
}
fn xml(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}
pub fn svg(layout: &Layout, labels: &[String], allow_overflow: bool) -> Result<Vec<u8>> {
    let f = local_font();
    let labels = checked(layout, labels, allow_overflow, f.as_ref())?;
    let (w, h, _, _) = layout.geometry()?;
    let family = f.as_ref().map(|f| f.family).unwrap_or("sans-serif");
    let fs = layout.font_pt * 25.4 / 72.;
    let mut s=format!("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{w}mm\" height=\"{h}mm\" viewBox=\"0 0 {w} {h}\">\n<title>Label sheet</title>\n<rect width=\"{w}\" height=\"{h}\" fill=\"white\"/>\n<defs>\n");
    for i in 0..labels.len() {
        let (x, y, cw, ch) = layout.cell(i)?;
        let p = layout.padding_mm;
        s.push_str(&format!("<clipPath id=\"cell{i}\"><rect x=\"{:.6}\" y=\"{:.6}\" width=\"{:.6}\" height=\"{:.6}\"/></clipPath>\n",x+p,y+p,cw-2.*p,ch-2.*p));
    }
    s.push_str("</defs>\n");
    for i in 0..layout.rows * layout.columns {
        let (x, y, cw, ch) = layout.cell(i)?;
        s.push_str(&format!("<rect x=\"{x:.6}\" y=\"{y:.6}\" width=\"{cw:.6}\" height=\"{ch:.6}\" fill=\"none\" stroke=\"#7b8590\" stroke-width=\"0.18\"/>\n"));
        if let Some(label) = labels.get(i) {
            s.push_str(&format!("<text x=\"{:.6}\" y=\"{:.6}\" dominant-baseline=\"middle\" text-anchor=\"middle\" clip-path=\"url(#cell{i})\" font-family=\"{family}, sans-serif\" font-size=\"{fs:.6}\" fill=\"#111\">{}</text>\n",x+cw/2.,y+ch/2.,xml(label)));
        }
    }
    s.push_str("</svg>\n");
    Ok(s.into_bytes())
}
fn pix(v: f64, scale: f64) -> i32 {
    (v * scale).round_ties_even() as i32
}
fn pixel(image: &mut [u8], width: usize, height: usize, x: i32, y: i32, rgb: [u8; 3]) {
    if x >= 0 && y >= 0 && (x as usize) < width && (y as usize) < height {
        let i = (y as usize * width + x as usize) * 3;
        image[i..i + 3].copy_from_slice(&rgb);
    }
}
pub fn png(layout: &Layout, labels: &[String], allow_overflow: bool) -> Result<Vec<u8>> {
    let f =
        local_font().ok_or("PNG export needs local DejaVu Sans, Segoe UI or Arial system font")?;
    let labels = checked(layout, labels, allow_overflow, Some(&f))?;
    let (w, h, _, _) = layout.geometry()?;
    let scale = layout.dpi as f64 / 25.4;
    let width = pix(w, scale) as usize;
    let height = pix(h, scale) as usize;
    let mut image = vec![255u8; width * height * 3];
    let px = (layout.font_pt * layout.dpi as f64 / 72.)
        .round_ties_even()
        .max(1.) as f32;
    for i in 0..layout.rows * layout.columns {
        let (x, y, cw, ch) = layout.cell(i)?;
        let (l, t, r, b) = (
            pix(x, scale),
            pix(y, scale),
            pix(x + cw, scale),
            pix(y + ch, scale),
        );
        if let Some(label) = labels.get(i) {
            let p = layout.padding_mm;
            let (cl, ct, cr, cb) = (
                pix(x + p, scale),
                pix(y + p, scale),
                pix(x + cw - p, scale),
                pix(y + ch - p, scale),
            );
            if cr <= cl || cb <= ct {
                return Err("Printable region smaller than one pixel".into());
            }
            let shaped = shape(&f.font, label, px);
            let (tx, ty) = (
                cl as f32 + (cr - cl) as f32 / 2. - (shaped.bounds.0 + shaped.bounds.2) / 2.,
                ct as f32 + (cb - ct) as f32 / 2. - (shaped.bounds.1 + shaped.bounds.3) / 2.,
            );
            for g in shaped.glyphs {
                let bounds = g.px_bounds();
                let gx = (bounds.min.x + tx).round() as i32;
                let gy = (bounds.min.y + ty).round() as i32;
                if gx >= cr
                    || gy >= cb
                    || gx + (bounds.width().ceil() as i32) <= cl
                    || gy + (bounds.height().ceil() as i32) <= ct
                {
                    continue;
                }
                g.draw(|dx, dy, a| {
                    let x = gx + dx as i32;
                    let y = gy + dy as i32;
                    if x >= cl
                        && x < cr
                        && y >= ct
                        && y < cb
                        && x >= 0
                        && y >= 0
                        && (x as usize) < width
                        && (y as usize) < height
                    {
                        let i = (y as usize * width + x as usize) * 3;
                        for k in 0..3 {
                            image[i + k] = (image[i + k] as f32 * (1. - a) + 17. * a).round() as u8;
                        }
                    }
                });
            }
        }
        let stroke = pix(0.18, scale).max(1);
        for n in 0..stroke {
            for xx in l..=r {
                pixel(&mut image, width, height, xx, t + n, [123, 133, 144]);
                pixel(&mut image, width, height, xx, b - n, [123, 133, 144]);
            }
            for yy in t..=b {
                pixel(&mut image, width, height, l + n, yy, [123, 133, 144]);
                pixel(&mut image, width, height, r - n, yy, [123, 133, 144]);
            }
        }
    }
    let mut out = vec![];
    {
        let mut encoder = ::png::Encoder::new(&mut out, width as u32, height as u32);
        encoder.set_color(::png::ColorType::Rgb);
        encoder.set_depth(::png::BitDepth::Eight);
        let ppm = (layout.dpi as f64 / 0.0254).round_ties_even() as u32;
        encoder.set_pixel_dims(Some(::png::PixelDimensions {
            xppu: ppm,
            yppu: ppm,
            unit: ::png::Unit::Meter,
        }));
        let mut writer = encoder.write_header().map_err(|e| e.to_string())?;
        writer.write_image_data(&image).map_err(|e| e.to_string())?;
    }
    Ok(out)
}
pub fn save_new(path: &Path, content: &[u8]) -> Result<()> {
    if cfg!(windows)
        && (path.to_string_lossy().starts_with("\\\\") || path.to_string_lossy().starts_with("//"))
    {
        return Err("Remote paths unsupported".into());
    }
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Destination exists or cannot be created; select a new filename")?;
    f.write_all(content)
        .map_err(|_| "Unable to save selected destination".into())
}
#[cfg(test)]
mod internal {
    use super::*;
    #[test]
    fn fallback() {
        let r = assess_with(&Layout::default(), &["A".into()], None).unwrap();
        assert!(r.measurement.contains("estimate"));
    }
}

pub mod imageinput;
use ab_glyph::{point, Font, FontArc, OutlinedGlyph, PxScale, ScaleFont};
use image::{Rgb, RgbImage};
use std::{
    collections::BTreeSet,
    fs,
    io::{Cursor, Write},
    path::{Path, PathBuf},
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub const PRESETS: [(&str, u32, u32); 4] = [
    ("A4 portrait", 2480, 3508),
    ("A4 landscape", 3508, 2480),
    ("Letter portrait", 2550, 3300),
    ("Letter landscape", 3300, 2550),
];
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Layout {
    pub width: u32,
    pub height: u32,
    pub rows: u32,
    pub cols: u32,
    pub margin: u32,
    pub gap: u32,
    pub cover: bool,
    pub labels: bool,
}
impl Default for Layout {
    fn default() -> Self {
        Self {
            width: 2480,
            height: 3508,
            rows: 4,
            cols: 3,
            margin: 120,
            gap: 36,
            cover: false,
            labels: false,
        }
    }
}
impl Layout {
    pub fn validate(&self) -> Result<()> {
        if !(64..=12000).contains(&self.width)
            || !(64..=12000).contains(&self.height)
            || self.width as u64 * self.height as u64 > 24_000_000
        {
            return Err("Page dimensions exceed limits".into());
        }
        if !(1..=10).contains(&self.rows)
            || !(1..=10).contains(&self.cols)
            || self.margin > 1000
            || self.gap > 500
        {
            return Err("Rows/columns 1–10, margin ≤1000, gap ≤500".into());
        }
        let w =
            self.width as i64 - 2 * self.margin as i64 - (self.cols - 1) as i64 * self.gap as i64;
        let h =
            self.height as i64 - 2 * self.margin as i64 - (self.rows - 1) as i64 * self.gap as i64;
        if w / (self.cols as i64) < 32 || h / (self.rows as i64) < 32 {
            return Err("Cells too small".into());
        }
        Ok(())
    }
    pub fn capacity(&self) -> usize {
        (self.rows * self.cols) as usize
    }
    pub fn pages(&self, n: usize) -> usize {
        n.div_ceil(self.capacity().max(1)).max(1)
    }
    pub fn boxes(&self) -> Result<Vec<[u32; 4]>> {
        self.validate()?;
        let (w, h) = (
            self.width - 2 * self.margin - (self.cols - 1) * self.gap,
            self.height - 2 * self.margin - (self.rows - 1) * self.gap,
        );
        Ok((0..self.rows)
            .flat_map(|r| {
                (0..self.cols).map(move |c| {
                    [
                        self.margin + c * self.gap + c * w / self.cols,
                        self.margin + r * self.gap + r * h / self.rows,
                        self.margin + c * self.gap + (c + 1) * w / self.cols,
                        self.margin + r * self.gap + (r + 1) * h / self.rows,
                    ]
                })
            })
            .collect())
    }
}
fn link(m: &fs::Metadata) -> bool {
    if m.file_type().is_symlink() {
        return true;
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if m.file_attributes() & 0x400 != 0 {
            return true;
        }
    }
    false
}
pub fn collect_folder(folder: &Path, recursive: bool) -> Result<(Vec<PathBuf>, bool)> {
    let m = fs::symlink_metadata(folder)?;
    if link(&m) || !m.is_dir() {
        return Err("Choose a real directory".into());
    }
    let root = folder.canonicalize()?;
    let (mut out, mut stack, mut seen, mut limited) = (vec![], vec![(root.clone(), 0)], 0, false);
    while let Some((dir, d)) = stack.pop() {
        let m = match fs::symlink_metadata(&dir) {
            Ok(m) => m,
            Err(_) => {
                limited = true;
                continue;
            }
        };
        if link(&m) || !m.is_dir() || !dir.canonicalize().is_ok_and(|p| p.starts_with(&root)) {
            limited = true;
            continue;
        }
        let rd = match fs::read_dir(&dir) {
            Ok(r) => r,
            Err(_) => {
                limited = true;
                continue;
            }
        };
        let mut entries = vec![];
        for ent in rd {
            if seen >= 10000 {
                limited = true;
                break;
            }
            seen += 1;
            match ent {
                Ok(e) => entries.push(e),
                Err(_) => limited = true,
            }
        }
        entries.sort_by_key(|e| {
            (
                e.file_name().to_string_lossy().to_lowercase(),
                e.file_name(),
            )
        });
        for e in entries {
            if out.len() >= 200 {
                limited = true;
                break;
            }
            let p = e.path();
            let m = match fs::symlink_metadata(&p) {
                Ok(m) => m,
                Err(_) => {
                    limited = true;
                    continue;
                }
            };
            if link(&m) {
                continue;
            }
            if m.is_dir() && recursive {
                if d < 16 {
                    stack.push((p, d + 1))
                } else {
                    limited = true
                }
            } else if m.is_file()
                && matches!(
                    p.extension()
                        .and_then(|e| e.to_str())
                        .unwrap_or("")
                        .to_ascii_lowercase()
                        .as_str(),
                    "png" | "jpg" | "jpeg" | "webp" | "bmp" | "gif" | "tif" | "tiff"
                )
            {
                out.push(p)
            }
        }
        if seen >= 10000 || out.len() >= 200 {
            limited = true;
            break;
        }
    }
    out.sort_by_key(|p| (p.to_string_lossy().to_lowercase(), p.clone()));
    Ok((out, limited))
}
pub fn ordered_unique(paths: Vec<PathBuf>) -> Result<Vec<PathBuf>> {
    let mut seen = BTreeSet::new();
    let mut out = vec![];
    for p in paths {
        let p = std::path::absolute(p)?;
        #[cfg(windows)]
        let key = p.to_string_lossy().to_lowercase();
        #[cfg(not(windows))]
        let key = p.clone();
        if seen.insert(key) {
            out.push(p);
            if out.len() > 200 {
                return Err("Choose at most 200 images".into());
            }
        }
    }
    Ok(out)
}
pub fn safe_basename(path: &Path) -> String {
    path.file_name().unwrap_or_default().to_string_lossy().chars().take(240).map(|c|if c.is_control()||matches!(c,'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}'){'?'}else{c}).collect()
}
struct LocalFont {
    font: FontArc,
    _family: &'static str,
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
                    return Some(LocalFont {
                        font,
                        _family: family,
                    });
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
fn text(im: &mut RgbImage, rect: [u32; 4], s: &str, font: Option<&LocalFont>, px: f32, c: [u8; 3]) {
    let Some(f) = font else { return };
    let [l, t, r, b] = rect;
    if r - l < 14 || b - t < 9 {
        return;
    }
    let mut s = s.to_string();
    let mut sh = shape(&f.font, &s, px);
    while sh.bounds.2 - sh.bounds.0 > (r - l - 6) as f32 && !s.is_empty() {
        s.pop();
        sh = shape(&f.font, &format!("{s}…"), px)
    }
    let (a, d, e, g) = sh.bounds;
    if e - a > (r - l - 6) as f32 || g - d > (b - t) as f32 {
        return;
    }
    let x = l as f32 + (r - l) as f32 / 2. - (a + e) / 2.;
    let y = t as f32 + (b - t) as f32 / 2. - (d + g) / 2.;
    for glyph in sh.glyphs {
        let q = glyph.px_bounds();
        glyph.draw(|dx, dy, v| {
            let xx = (x + q.min.x + dx as f32).round() as i64;
            let yy = (y + q.min.y + dy as f32).round() as i64;
            if xx >= l as i64
                && xx < r as i64
                && yy >= t as i64
                && yy < b as i64
                && xx >= 0
                && yy >= 0
                && (xx as u32) < im.width()
                && (yy as u32) < im.height()
            {
                let p = im.get_pixel_mut(xx as u32, yy as u32);
                for k in 0..3 {
                    p[k] = (p[k] as f32 * (1. - v) + c[k] as f32 * v).round() as u8
                }
            }
        });
    }
}
#[derive(Debug)]
pub struct Issue {
    pub slot: usize,
    pub reason: String,
}
pub struct Sheet {
    pub image: RgbImage,
    pub page: usize,
    pub page_count: usize,
    pub count: usize,
    pub issues: Vec<Issue>,
}
pub fn render(
    paths: &[PathBuf],
    lo: &Layout,
    page: usize,
    preview: Option<u32>,
    cancel: &impl Fn() -> bool,
) -> Result<Sheet> {
    lo.validate()?;
    if paths.is_empty() || paths.len() > 200 || page < 1 || page > lo.pages(paths.len()) {
        return Err("Invalid selection or page".into());
    }
    let ratio = match preview {
        Some(v) if (200..=1600).contains(&v) => (v as f64 / lo.width.max(lo.height) as f64).min(1.),
        Some(_) => return Err("Preview limit 200–1600".into()),
        None => 1.,
    };
    let (w, h) = (
        (lo.width as f64 * ratio).round().max(1.) as u32,
        (lo.height as f64 * ratio).round().max(1.) as u32,
    );
    let font = local_font();
    if lo.labels && font.is_none() {
        return Err("Filename labels require a known system font".into());
    }
    let mut out = RgbImage::from_pixel(w, h, Rgb([255; 3]));
    let mut issues = vec![];
    let start = (page - 1) * lo.capacity();
    let list = &paths[start..paths.len().min(start + lo.capacity())];
    for (idx, (p, [fl, ft, fr, fb])) in list.iter().zip(lo.boxes()?).enumerate() {
        if cancel() {
            return Err("Cancelled".into());
        }
        let sx = |v: u32| (v as f64 * w as f64 / lo.width as f64).round() as u32;
        let sy = |v: u32| (v as f64 * h as f64 / lo.height as f64).round() as u32;
        let (l, t, r, b) = (sx(fl), sy(ft), sx(fr), sy(fb));
        let (cw, ch) = ((r - l).max(1), (b - t).max(1));
        let label = if lo.labels {
            let full = ((fb - ft) as f64 * 0.1).round() as u32;
            (((full.clamp(18, 80)).min((fb - ft) / 3)) as f64 * ratio)
                .round()
                .max(1.) as u32
        } else {
            0
        };
        let label = label.min(ch - 1);
        let ph = ch - label;
        let paint = |im: &mut RgbImage, c: Rgb<u8>| {
            for y in t..b.min(h) {
                for x in l..r.min(w) {
                    im.put_pixel(x, y, c)
                }
            }
        };
        paint(&mut out, Rgb([242, 244, 245]));
        let loaded = (|| {
            let before = fs::symlink_metadata(p)?;
            if link(&before) || !before.is_file() {
                return Err("Not a regular image".into());
            }
            let im = imageinput::open_image(p, 128 * 1024 * 1024, 24_000_000, 12000, false)?.image;
            if imageinput::sig(&before) != imageinput::sig(&fs::symlink_metadata(p)?) {
                return Err("Image changed".into());
            }
            Ok::<_, Box<dyn std::error::Error + Send + Sync>>(im)
        })();
        match loaded {
            Ok(im) => {
                let rgba = im.to_rgba8();
                let rgb = RgbImage::from_fn(rgba.width(), rgba.height(), |x, y| {
                    let p = rgba.get_pixel(x, y);
                    let a = p[3] as u32;
                    Rgb(std::array::from_fn(|i| {
                        ((p[i] as u32 * a + 255 * (255 - a) + 127) / 255) as u8
                    }))
                });
                let im = image::DynamicImage::ImageRgb8(rgb);
                let resized = if lo.cover {
                    im.resize_to_fill(cw, ph, image::imageops::FilterType::Lanczos3)
                } else {
                    im.resize(cw, ph, image::imageops::FilterType::Lanczos3)
                }
                .to_rgb8();
                image::imageops::overlay(
                    &mut out,
                    &resized,
                    (l + (cw - resized.width()) / 2) as i64,
                    (t + (ph - resized.height()) / 2) as i64,
                );
            }
            Err(_) => {
                issues.push(Issue {
                    slot: start + idx + 1,
                    reason: "Unavailable or unsupported image".into(),
                });
                paint(&mut out, Rgb([252, 236, 236]));
                text(
                    &mut out,
                    [l, t, r, t + ph],
                    "Unavailable",
                    font.as_ref(),
                    (ph as f32 / 5.).clamp(9., 24.),
                    [154, 48, 48],
                );
            }
        }
        if label > 0 {
            for y in (t + ph)..b.min(h) {
                for x in l..r.min(w) {
                    out.put_pixel(x, y, Rgb([255; 3]))
                }
            }
            text(
                &mut out,
                [l, t + ph, r, b],
                &safe_basename(p),
                font.as_ref(),
                (label as f32 * 0.62).clamp(8., 80.),
                [48, 56, 64],
            );
        }
    }
    if cancel() {
        return Err("Cancelled".into());
    }
    Ok(Sheet {
        image: out,
        page,
        page_count: lo.pages(paths.len()),
        count: list.len(),
        issues,
    })
}
pub fn export(s: &Sheet, p: &Path, allow: bool) -> Result<()> {
    if !p
        .extension()
        .and_then(|e| e.to_str())
        .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    {
        return Err("Choose a new PNG".into());
    }
    if !allow && !s.issues.is_empty() {
        return Err("Confirm placeholders explicitly".into());
    }
    let mut buf = Cursor::new(Vec::new());
    image::DynamicImage::ImageRgb8(s.image.clone()).write_to(&mut buf, image::ImageFormat::Png)?;
    let mut o = fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    let mut f = o.open(p)?;
    f.write_all(buf.get_ref())?;
    f.sync_all()?;
    Ok(())
}

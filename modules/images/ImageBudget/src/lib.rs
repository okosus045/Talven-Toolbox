mod imageinput;
use image::{metadata::Orientation, DynamicImage, GenericImageView, ImageEncoder};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    borrow::Cow,
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::Path,
    process::{Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant},
};
pub type Result<T> = std::result::Result<T, String>;
const MAX_INPUT: u64 = 48 * 1024 * 1024;
const MAX_OUTPUT: u64 = 32 * 1024 * 1024;
const MAX_PIXELS: u64 = 25_000_000;
const MAX_SIDE: u32 = 8192;
const MAX_ATTEMPTS: usize = 14;
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Options {
    pub format: String,
    pub target_bytes: u64,
    pub max_width: u32,
    pub max_height: u32,
    pub quality_min: u8,
    pub quality_max: u8,
    pub matte: Option<String>,
    pub keep_dimensions: bool,
    pub keep_metadata: bool,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            format: "jpeg".into(),
            target_bytes: 500 * 1024,
            max_width: 8192,
            max_height: 8192,
            quality_min: 35,
            quality_max: 95,
            matte: None,
            keep_dimensions: false,
            keep_metadata: false,
        }
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Report {
    pub version: String,
    pub source_format: String,
    pub source_bytes: u64,
    pub source_dimensions: (u32, u32),
    pub oriented_dimensions: (u32, u32),
    pub format: String,
    pub target_bytes: u64,
    pub output_bytes: u64,
    pub within_budget: bool,
    pub output_dimensions: (u32, u32),
    pub jpeg_quality: Option<u8>,
    pub encodes: usize,
    pub resized: bool,
    pub source_transparency: bool,
    pub matte: Option<String>,
    pub metadata_policy: String,
    pub supported_metadata_kept: Vec<String>,
    pub notes: Vec<String>,
}
#[derive(Clone, Debug)]
pub struct Preview {
    pub data: Vec<u8>,
    pub report: Report,
    signature: imageinput::Signature,
    digest: String,
}
fn matte_color(s: &str) -> Result<[u8; 3]> {
    if s.len() != 7 || !s.starts_with('#') || !s[1..].bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("Matte must be color such as #ffffff".into());
    }
    Ok([
        u8::from_str_radix(&s[1..3], 16).unwrap(),
        u8::from_str_radix(&s[3..5], 16).unwrap(),
        u8::from_str_radix(&s[5..7], 16).unwrap(),
    ])
}
pub fn validate(o: &Options) -> Result<()> {
    if !matches!(o.format.as_str(), "jpeg" | "png")
        || !(1..=MAX_OUTPUT).contains(&o.target_bytes)
        || !(1..=MAX_SIDE).contains(&o.max_width)
        || !(1..=MAX_SIDE).contains(&o.max_height)
        || o.quality_min < 1
        || o.quality_max > 95
        || o.quality_min > o.quality_max
    {
        return Err("Invalid output format, target, dimensions or quality range".into());
    }
    if let Some(s) = &o.matte {
        matte_color(s)?;
    }
    Ok(())
}
pub fn fit(w: u32, h: u32, max_w: u32, max_h: u32) -> (u32, u32) {
    let scale = 1f64
        .min(max_w as f64 / w as f64)
        .min(max_h as f64 / h as f64);
    (
        ((w as f64 * scale) as u32).max(1).min(max_w),
        ((h as f64 * scale) as u32).max(1).min(max_h),
    )
}
fn shrink(original: (u32, u32), current: (u32, u32), size: u64, target: u64) -> (u32, u32) {
    let factor = ((target as f64 / size.max(1) as f64).sqrt() * 0.93).clamp(0.18, 0.90);
    fit(
        original.0,
        original.1,
        ((current.0 as f64 * factor) as u32).max(1),
        ((current.1 as f64 * factor) as u32).max(1),
    )
}
fn check(c: Option<&AtomicBool>) -> Result<()> {
    if c.is_some_and(|x| x.load(Ordering::Relaxed)) {
        return Err("Operation cancelled".into());
    }
    Ok(())
}
#[derive(Clone, Default)]
struct Meta {
    icc: Option<Vec<u8>>,
    exif: Option<Vec<u8>>,
    dpi: Option<(f64, f64)>,
}
fn encode(im: &DynamicImage, format: &str, quality: Option<u8>, m: &Meta) -> Result<Vec<u8>> {
    let mut out = vec![];
    if format == "jpeg" {
        let mut encoder = image::codecs::jpeg::JpegEncoder::new_with_quality(
            &mut out,
            quality.ok_or("Missing JPEG quality")?,
        );
        if let Some(icc) = &m.icc {
            encoder
                .set_icc_profile(icc.clone())
                .map_err(|_| "JPEG ICC unsupported")?;
        }
        if let Some(exif) = &m.exif {
            encoder
                .set_exif_metadata(exif.clone())
                .map_err(|_| "JPEG EXIF unsupported")?;
        }
        if let Some((x, y)) = m.dpi {
            encoder.set_pixel_density(image::codecs::jpeg::PixelDensity {
                density: (
                    x.round().clamp(1., 65535.) as u16,
                    y.round().clamp(1., 65535.) as u16,
                ),
                unit: image::codecs::jpeg::PixelDensityUnit::Inches,
            });
        }
        encoder
            .encode_image(im)
            .map_err(|_| "JPEG encoder could not write selected image/metadata")?;
    } else {
        let (w, h) = im.dimensions();
        let mut info = png::Info::with_size(w, h);
        let bytes: Cow<'_, [u8]> = match im {
            DynamicImage::ImageLuma8(v) => {
                info.color_type = png::ColorType::Grayscale;
                info.bit_depth = png::BitDepth::Eight;
                Cow::Borrowed(v.as_raw())
            }
            DynamicImage::ImageRgb8(v) => {
                info.color_type = png::ColorType::Rgb;
                info.bit_depth = png::BitDepth::Eight;
                Cow::Borrowed(v.as_raw())
            }
            DynamicImage::ImageRgba8(v) => {
                info.color_type = png::ColorType::Rgba;
                info.bit_depth = png::BitDepth::Eight;
                Cow::Borrowed(v.as_raw())
            }
            DynamicImage::ImageLuma16(v) => {
                info.color_type = png::ColorType::Grayscale;
                info.bit_depth = png::BitDepth::Sixteen;
                Cow::Owned(v.as_raw().iter().flat_map(|x| x.to_be_bytes()).collect())
            }
            _ => return Err("Unsupported PNG pixel format".into()),
        };
        if let Some(icc) = &m.icc {
            info.icc_profile = Some(Cow::Borrowed(icc));
        }
        if let Some(exif) = &m.exif {
            info.exif_metadata = Some(Cow::Borrowed(exif));
        }
        if let Some((x, y)) = m.dpi {
            info.pixel_dims = Some(png::PixelDimensions {
                xppu: (x / 0.0254).round() as u32,
                yppu: (y / 0.0254).round() as u32,
                unit: png::Unit::Meter,
            });
        }
        let mut encoder =
            png::Encoder::with_info(&mut out, info).map_err(|_| "PNG encoder failed")?;
        encoder.set_compression(png::Compression::High);
        let mut writer = encoder.write_header().map_err(|_| "PNG header failed")?;
        writer
            .write_image_data(&bytes)
            .map_err(|_| "PNG encoding failed")?;
    }
    Ok(out)
}
fn jpeg_search(
    im: &DynamicImage,
    o: &Options,
    m: &Meta,
    c: Option<&AtomicBool>,
) -> Result<(Option<Vec<u8>>, Option<u8>, u64, usize)> {
    let (lo, hi) = (o.quality_min, o.quality_max);
    check(c)?;
    let high = encode(im, "jpeg", Some(hi), m)?;
    let mut attempts = 1;
    let mut smallest = high.len() as u64;
    if smallest <= o.target_bytes {
        return Ok((Some(high), Some(hi), smallest, attempts));
    }
    if lo == hi {
        return Ok((None, None, smallest, attempts));
    }
    drop(high);
    check(c)?;
    let low = encode(im, "jpeg", Some(lo), m)?;
    attempts += 1;
    smallest = smallest.min(low.len() as u64);
    if low.len() as u64 > o.target_bytes {
        return Ok((None, None, smallest, attempts));
    }
    let (mut best, mut best_q) = (low, lo);
    let (mut left, mut right) = (lo as i16 + 1, hi as i16 - 1);
    while left <= right {
        check(c)?;
        let q = ((left + right) / 2) as u8;
        let candidate = encode(im, "jpeg", Some(q), m)?;
        attempts += 1;
        smallest = smallest.min(candidate.len() as u64);
        if candidate.len() as u64 <= o.target_bytes {
            if q > best_q {
                best = candidate;
                best_q = q;
            }
            left = q as i16 + 1;
        } else {
            right = q as i16 - 1;
        }
    }
    Ok((Some(best), Some(best_q), smallest, attempts))
}
pub fn make_preview(path: &Path, o: &Options, c: Option<&AtomicBool>) -> Result<Preview> {
    validate(o)?;
    check(c)?;
    let mut loaded =
        imageinput::open_image(path, MAX_INPUT, MAX_PIXELS, MAX_SIDE, o.keep_metadata)?;
    let oriented = loaded.image.dimensions();
    let mut notes = vec![];
    if loaded.orientation != Orientation::NoTransforms {
        notes.push("EXIF orientation was applied before aspect-ratio calculation.".into());
    }
    let high = matches!(loaded.image, DynamicImage::ImageLuma16(_));
    if high && o.format != "png" {
        return Err("16-bit grayscale is only supported for PNG output without resizing".into());
    }
    if matches!(
        loaded.image,
        DynamicImage::ImageLumaA16(_)
            | DynamicImage::ImageRgb16(_)
            | DynamicImage::ImageRgba16(_)
            | DynamicImage::ImageRgb32F(_)
            | DynamicImage::ImageRgba32F(_)
    ) {
        return Err("Unsupported high-depth pixel mode".into());
    }
    let alpha_mode = loaded.image.color().has_alpha();
    let rgba = if alpha_mode {
        Some(loaded.image.to_rgba8())
    } else {
        None
    };
    let transparency = rgba
        .as_ref()
        .is_some_and(|v| v.pixels().any(|p| p.0[3] < 255));
    let mut matte_used = None;
    let pixels = if o.format == "jpeg" {
        if transparency {
            let matte = o
                .matte
                .as_ref()
                .ok_or("JPEG cannot store transparency. Choose explicit matte or PNG")?;
            let bg = matte_color(matte)?;
            matte_used = Some(matte.clone());
            notes.push(
                "Transparency composited onto the selected matte; JPEG has no alpha channel."
                    .into(),
            );
            let rgba = rgba.unwrap();
            let mut rgb = image::RgbImage::new(rgba.width(), rgba.height());
            for (x, y, p) in rgba.enumerate_pixels() {
                let a = p.0[3] as u32;
                rgb.put_pixel(
                    x,
                    y,
                    image::Rgb(std::array::from_fn(|i| {
                        ((p.0[i] as u32 * a + bg[i] as u32 * (255 - a) + 127) / 255) as u8
                    })),
                );
            }
            DynamicImage::ImageRgb8(rgb)
        } else if matches!(loaded.image, DynamicImage::ImageLuma8(_)) {
            loaded.image
        } else {
            DynamicImage::ImageRgb8(loaded.image.into_rgb8())
        }
    } else if let Some(rgba) = rgba {
        DynamicImage::ImageRgba8(rgba)
    } else if matches!(
        loaded.image,
        DynamicImage::ImageLuma8(_) | DynamicImage::ImageLuma16(_) | DynamicImage::ImageRgb8(_)
    ) {
        loaded.image
    } else {
        DynamicImage::ImageRgb8(loaded.image.into_rgb8())
    };
    if loaded.cmyk {
        notes.push("CMYK converted to RGB; original color interpretation may differ.".into());
    }
    let mut meta = Meta::default();
    let mut kept = vec![];
    if o.keep_metadata {
        if !loaded.cmyk {
            if let Some(icc) = loaded.icc.take() {
                let space = icc.get(16..20);
                let gray = matches!(
                    pixels,
                    DynamicImage::ImageLuma8(_) | DynamicImage::ImageLuma16(_)
                );
                if (gray && space == Some(b"GRAY")) || (!gray && space == Some(b"RGB ")) {
                    meta.icc = Some(icc);
                    kept.push("ICC".into());
                } else {
                    notes.push(
                        "Source profile was not compatible with converted pixel mode.".into(),
                    );
                }
            }
        }
        if let Some(exif) = loaded.exif.take() {
            if o.format != "jpeg" || exif.len() <= 60 * 1024 {
                meta.exif = Some(exif);
                kept.push("EXIF".into());
            } else {
                notes.push("EXIF too large for JPEG marker; not retained.".into());
            }
        }
        if let Some(dpi) = loaded.dpi {
            meta.dpi = Some(dpi);
            kept.push("DPI".into());
        }
        notes.push("Metadata preservation is explicit/best-effort and may retain private EXIF/GPS. Unsupported text/chunks are not copied.".into());
    } else if loaded.icc.is_some() {
        notes.push("Source color profile removed with metadata; viewing colors may differ.".into());
    }
    let mut size = fit(oriented.0, oriented.1, o.max_width, o.max_height);
    if o.keep_dimensions && size != oriented {
        return Err("Dimension limit conflicts with Keep dimensions".into());
    }
    if high && size != oriented {
        return Err("16-bit grayscale PNG requires original dimensions".into());
    }
    let mut encodes = 0;
    let mut quality = None;
    let mut output = None;
    for _ in 0..MAX_ATTEMPTS {
        check(c)?;
        let resized = if size != oriented {
            if o.keep_dimensions || high {
                return Err("Target cannot be met without reducing dimensions".into());
            }
            Cow::Owned(pixels.resize_exact(size.0, size.1, image::imageops::FilterType::Lanczos3))
        } else {
            Cow::Borrowed(&pixels)
        };
        let smallest = if o.format == "jpeg" {
            let (data, q, smallest, n) = jpeg_search(&resized, o, &meta, c)?;
            encodes += n;
            if data.is_some() {
                output = data;
                quality = q;
                break;
            }
            smallest
        } else {
            let data = encode(&resized, "png", None, &meta)?;
            encodes += 1;
            let n = data.len() as u64;
            if n <= o.target_bytes {
                output = Some(data);
                break;
            }
            n
        };
        if o.keep_dimensions || high || size == (1, 1) {
            break;
        }
        let next = shrink(oriented, size, smallest, o.target_bytes);
        if next == size {
            break;
        }
        size = next;
    }
    let output=output.ok_or("Target cannot be met under selected quality/dimension limits. Try larger target or allow resizing")?;
    if output.len() as u64 > o.target_bytes {
        return Err("Internal target verification failed".into());
    }
    if imageinput::source_stat(path, MAX_INPUT)?.0 != loaded.signature {
        return Err("Source changed while calculating preview".into());
    }
    if size != oriented {
        notes.push("Resolution reduced with Lanczos; aspect ratio preserved to integer-pixel rounding. Resizing changes pixels, even for PNG.".into());
    }
    if o.format == "png" {
        notes.push("PNG compression is lossless for resulting pixel buffer; no palette quantization was used.".into());
    } else {
        notes.push("JPEG quality is the highest fitting tested candidate, not an exhaustive/global optimum.".into());
    }
    let report = Report {
        version: "0.2.0".into(),
        source_format: loaded.source_format,
        source_bytes: loaded.source_bytes,
        source_dimensions: loaded.raw_size,
        oriented_dimensions: oriented,
        format: o.format.clone(),
        target_bytes: o.target_bytes,
        output_bytes: output.len() as u64,
        within_budget: true,
        output_dimensions: size,
        jpeg_quality: quality,
        encodes,
        resized: size != oriented,
        source_transparency: transparency,
        matte: matte_used,
        metadata_policy: if o.keep_metadata {
            "keep-supported"
        } else {
            "strip-source"
        }
        .into(),
        supported_metadata_kept: kept,
        notes,
    };
    let digest = format!("{:x}", Sha256::digest(&output));
    Ok(Preview {
        data: output,
        report,
        signature: loaded.signature,
        digest,
    })
}
pub fn worker(path: &Path, options_path: &Path, dir: &Path) -> Result<()> {
    let mut raw = vec![];
    fs::File::open(options_path)
        .map_err(|_| "Cannot read worker options")?
        .take(4097)
        .read_to_end(&mut raw)
        .map_err(|_| "Cannot read worker options")?;
    if raw.len() > 4096 {
        return Err("Worker options too large".into());
    }
    let o: Options = serde_json::from_slice(&raw).map_err(|_| "Invalid worker options")?;
    let p = make_preview(path, &o, None)?;
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join("encoded.bin"))
        .map_err(|_| "Cannot create worker output")?;
    f.write_all(&p.data)
        .map_err(|_| "Cannot write worker output")?;
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join("report.json"))
        .map_err(|_| "Cannot create worker report")?;
    serde_json::to_writer(
        &mut f,
        &serde_json::json!({"report":p.report,"digest":p.digest}),
    )
    .map_err(|_| "Cannot write worker report".into())
}
pub fn run_worker(
    executable: &Path,
    path: &Path,
    o: &Options,
    c: Option<&AtomicBool>,
    timeout: Duration,
) -> Result<Preview> {
    validate(o)?;
    check(c)?;
    let (signature, _) = imageinput::source_stat(path, MAX_INPUT)?;
    let d = tempfile::Builder::new()
        .prefix("imagebudget-")
        .tempdir()
        .map_err(|_| "Cannot create private worker directory")?;
    let opts = d.path().join("options.json");
    fs::write(
        &opts,
        serde_json::to_vec(o).map_err(|_| "Cannot serialize worker options")?,
    )
    .map_err(|_| "Cannot write worker options")?;
    let mut child = Command::new(executable)
        .arg("__worker")
        .arg(path)
        .arg(&opts)
        .arg(d.path())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|_| "Cannot start image worker")?;
    let start = Instant::now();
    let status = loop {
        if c.is_some_and(|x| x.load(Ordering::Relaxed)) || start.elapsed() >= timeout {
            let _ = child.kill();
            let _ = child.wait();
            return Err(if c.is_some_and(|x| x.load(Ordering::Relaxed)) {
                "Operation cancelled"
            } else {
                "Image worker timed out"
            }
            .into());
        }
        match child.try_wait() {
            Ok(Some(s)) => break s,
            Ok(None) => std::thread::sleep(Duration::from_millis(20)),
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Worker state unavailable".into());
            }
        }
    };
    if !status.success() {
        let mut error = String::new();
        if let Some(s) = child.stderr.take() {
            let _ = s.take(4096).read_to_string(&mut error);
        }
        return Err(if error.trim().is_empty() {
            "Image worker failed".into()
        } else {
            error.trim().into()
        });
    }
    let mut report_bytes = vec![];
    fs::File::open(d.path().join("report.json"))
        .map_err(|_| "Missing worker report")?
        .take(64 * 1024 + 1)
        .read_to_end(&mut report_bytes)
        .map_err(|_| "Cannot read worker report")?;
    if report_bytes.len() > 64 * 1024 {
        return Err("Worker report exceeds limit".into());
    }
    let envelope: serde_json::Value =
        serde_json::from_slice(&report_bytes).map_err(|_| "Invalid worker report")?;
    let report: Report =
        serde_json::from_value(envelope["report"].clone()).map_err(|_| "Invalid worker report")?;
    let digest = envelope["digest"]
        .as_str()
        .ok_or("Missing worker fingerprint")?
        .to_owned();
    let mut data = vec![];
    fs::File::open(d.path().join("encoded.bin"))
        .map_err(|_| "Missing worker bytes")?
        .take(MAX_OUTPUT + 1)
        .read_to_end(&mut data)
        .map_err(|_| "Cannot read worker bytes")?;
    if format!("{:x}", Sha256::digest(&data)) != digest
        || data.len() as u64 != report.output_bytes
        || data.len() as u64 > o.target_bytes
        || report.target_bytes != o.target_bytes
        || report.format != o.format
        || !report.within_budget
        || imageinput::source_stat(path, MAX_INPUT)?.0 != signature
    {
        return Err("Worker verification failed or source changed".into());
    }
    let format = image::guess_format(&data).map_err(|_| "Worker produced invalid image")?;
    if (o.format == "png" && format != image::ImageFormat::Png)
        || (o.format == "jpeg" && format != image::ImageFormat::Jpeg)
    {
        return Err("Worker output format mismatch".into());
    }
    let dims = image::ImageReader::with_format(std::io::Cursor::new(&data), format)
        .into_dimensions()
        .map_err(|_| "Worker output dimensions invalid")?;
    if dims != report.output_dimensions {
        return Err("Worker dimensions mismatch".into());
    }
    Ok(Preview {
        data,
        report,
        signature,
        digest,
    })
}
pub fn save_new(source: &Path, dest: &Path, p: &Preview) -> Result<()> {
    let ext = dest
        .extension()
        .and_then(|x| x.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    if (p.report.format == "jpeg" && !matches!(ext.as_str(), "jpg" | "jpeg"))
        || (p.report.format == "png" && ext != "png")
    {
        return Err("Destination extension must match encoded format".into());
    }
    if format!("{:x}", Sha256::digest(&p.data)) != p.digest
        || p.data.len() as u64 != p.report.output_bytes
        || p.data.len() as u64 > p.report.target_bytes
        || imageinput::source_stat(source, MAX_INPUT)?.0 != p.signature
    {
        return Err("Preview size or source changed; recalculate".into());
    }
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dest)
        .map_err(|_| "Choose new file, not original or existing path")?;
    file.write_all(&p.data)
        .and_then(|_| file.sync_all())
        .map_err(|_| "Incomplete output; new partial file may remain".into())
}

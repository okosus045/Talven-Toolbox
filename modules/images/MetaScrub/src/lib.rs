mod fileguard;
use image::{DynamicImage, ImageDecoder, ImageEncoder, ImageFormat, ImageReader, RgbaImage};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeSet,
    io::{Cursor, Read, Write},
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
const MAX_INPUT: u64 = 128 * 1024 * 1024;
const MAX_PIXELS: u64 = 40_000_000;
const MAX_SIDE: u32 = 20_000;
const MAX_OUTPUT: u64 = 210 * 1024 * 1024;
#[derive(Debug, Serialize, Default)]
pub struct Report {
    pub schema: u32,
    pub format: String,
    pub source_mode: String,
    pub source_pixels: [u32; 2],
    pub source_bytes: u64,
    pub known_info_keys: BTreeSet<String>,
    pub other_info_key_count: usize,
    pub known_text_keys: BTreeSet<String>,
    pub other_text_key_count: usize,
    pub exif_keys: BTreeSet<String>,
    pub other_exif_key_count: usize,
    pub gps_present: Option<bool>,
    pub exif_structure_available: bool,
    pub decoded_pixels: [u32; 2],
    pub normalized_mode: String,
    pub decoded_rgba_sha256: String,
    pub warnings: Vec<String>,
}
pub struct Audit {
    pub image: RgbaImage,
    pub report: Report,
}
fn cancel(c: &AtomicBool) -> Result<(), String> {
    if c.load(Ordering::Relaxed) {
        Err("Operation cancelled".into())
    } else {
        Ok(())
    }
}
fn dims(w: u32, h: u32) -> Result<(), String> {
    if w == 0 || h == 0 || w > MAX_SIDE || h > MAX_SIDE || u64::from(w) * u64::from(h) > MAX_PIXELS
    {
        Err("Image dimensions exceed limits".into())
    } else {
        Ok(())
    }
}
fn pixels(img: &RgbaImage, c: &AtomicBool) -> Result<String, String> {
    let mut h = Sha256::new();
    h.update(b"MetaScrub-RGBA-v1\0");
    h.update(img.width().to_be_bytes());
    h.update(img.height().to_be_bytes());
    for x in img.as_raw().chunks(1024 * 1024) {
        cancel(c)?;
        h.update(x);
    }
    Ok(format!("{:x}", h.finalize()))
}
fn exif(data: &[u8], r: &mut Report) {
    let data = data.strip_prefix(b"Exif\0\0").unwrap_or(data);
    let little = match data.get(..2) {
        Some(b"II") => true,
        Some(b"MM") => false,
        _ => {
            r.exif_structure_available = false;
            r.gps_present = None;
            return;
        }
    };
    let u16at = |p: usize| -> Option<u16> {
        let x: [u8; 2] = data.get(p..p.checked_add(2)?)?.try_into().ok()?;
        Some(if little {
            u16::from_le_bytes(x)
        } else {
            u16::from_be_bytes(x)
        })
    };
    let u32at = |p: usize| -> Option<u32> {
        let x: [u8; 4] = data.get(p..p.checked_add(4)?)?.try_into().ok()?;
        Some(if little {
            u32::from_le_bytes(x)
        } else {
            u32::from_be_bytes(x)
        })
    };
    let result = (|| -> Option<BTreeSet<u16>> {
        if u16at(2)? != 42 {
            return None;
        }
        let mut offsets = vec![u32at(4)? as usize];
        let mut keys = BTreeSet::new();
        let mut seen = BTreeSet::new();
        while let Some(pos) = offsets.pop() {
            if !seen.insert(pos) || seen.len() > 4 {
                return None;
            }
            let n = u16at(pos)? as usize;
            if n > 4096 {
                return None;
            }
            for i in 0..n {
                let p = pos.checked_add(2 + i * 12)?;
                let tag = u16at(p)?;
                data.get(p..p.checked_add(12)?)?;
                keys.insert(tag);
                if tag == 34665 {
                    if u16at(p + 2)? != 4 || u32at(p + 4)? != 1 {
                        return None;
                    }
                    offsets.push(u32at(p + 8)? as usize)
                }
            }
        }
        Some(keys)
    })();
    if let Some(keys) = result {
        r.gps_present = Some(r.gps_present.unwrap_or(false) || keys.contains(&34853));
        for k in keys {
            let label = match k {
                271 => "Make",
                272 => "Model",
                274 => "Orientation",
                282 => "XResolution",
                283 => "YResolution",
                296 => "ResolutionUnit",
                305 => "Software",
                306 => "DateTime",
                315 => "Artist",
                33432 => "Copyright",
                34665 => "ExifIFD",
                34853 => "GPSInfo",
                37500 => "MakerNote",
                37510 => "UserComment",
                36867 => "DateTimeOriginal",
                36868 => "DateTimeDigitized",
                42016 => "ImageUniqueID",
                42032 => "CameraOwnerName",
                42033 => "BodySerialNumber",
                42034 => "LensSpecification",
                42035 => "LensMake",
                42036 => "LensModel",
                42037 => "LensSerialNumber",
                40965 => "InteropIFD",
                _ => {
                    r.other_exif_key_count += 1;
                    continue;
                }
            };
            r.exif_keys.insert(label.into());
        }
    } else {
        r.exif_structure_available = false;
        r.gps_present = None;
    }
}
fn info(r: &mut Report, s: &str) {
    r.known_info_keys.insert(s.into());
}
fn png_chunks(
    b: &[u8],
    r: &mut Report,
    clean: bool,
    c: &AtomicBool,
) -> Result<(usize, usize), String> {
    if !b.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err("Not PNG".into());
    }
    let mut pos = 8;
    let mut count = 0;
    let mut idat = 0;
    let mut end = false;
    let mut idat_ended = false;
    while pos < b.len() {
        cancel(c)?;
        let h = b.get(pos..pos + 8).ok_or("Truncated PNG header")?;
        let n = u32::from_be_bytes(h[..4].try_into().unwrap()) as usize;
        let kind = &h[4..];
        let data_end = pos.checked_add(8 + n).ok_or("Chunk overflow")?;
        let data = b.get(pos + 8..data_end).ok_or("Truncated PNG payload")?;
        let crc = b
            .get(data_end..data_end + 4)
            .ok_or("Truncated PNG checksum")?;
        if crc32fast::hash(&b[pos + 4..data_end]) != u32::from_be_bytes(crc.try_into().unwrap()) {
            return Err("PNG chunk CRC mismatch".into());
        }
        count += 1;
        if count > 100_000 {
            return Err("Too many chunks".into());
        }
        if count == 1 && kind != b"IHDR" {
            return Err("Invalid PNG order".into());
        }
        if idat > 0 && kind != b"IDAT" {
            idat_ended = true
        }
        match kind {
            b"IHDR" => {
                if count != 1 || n != 13 {
                    return Err("Malformed PNG header".into());
                }
                dims(
                    u32::from_be_bytes(data[..4].try_into().unwrap()),
                    u32::from_be_bytes(data[4..8].try_into().unwrap()),
                )?;
            }
            b"IDAT" => {
                if idat_ended {
                    return Err("Noncontiguous IDAT".into());
                }
                idat += 1
            }
            b"IEND" => {
                if n != 0 || idat == 0 {
                    return Err("Invalid PNG end".into());
                }
                end = true;
                pos = data_end + 4;
                break;
            }
            _ if clean => return Err("Unexpected PNG ancillary chunk".into()),
            b"acTL" | b"fcTL" | b"fdAT" => return Err("Animated PNG unsupported".into()),
            b"eXIf" => {
                info(r, "exif");
                exif(data, r)
            }
            b"iCCP" => info(r, "icc_profile"),
            b"pHYs" => info(r, "dpi"),
            b"gAMA" => info(r, "gamma"),
            b"cHRM" => info(r, "chromaticity"),
            b"sRGB" => info(r, "srgb"),
            b"tRNS" => info(r, "transparency"),
            b"bKGD" => info(r, "background"),
            b"tEXt" | b"zTXt" | b"iTXt" => {
                let key = data.split(|x| *x == 0).next().unwrap_or(&[]);
                let known = [
                    b"Title".as_slice(),
                    b"Author",
                    b"Description",
                    b"Copyright",
                    b"Creation Time",
                    b"Software",
                    b"Disclaimer",
                    b"Warning",
                    b"Source",
                    b"Comment",
                ];
                if known.contains(&key) {
                    r.known_text_keys
                        .insert(String::from_utf8_lossy(key).into_owned());
                } else if key == b"XML:com.adobe.xmp" {
                    info(r, "xmp");
                } else {
                    r.other_text_key_count += 1;
                }
            }
            b"PLTE" => (),
            _ => r.other_info_key_count += 1,
        }
        pos = data_end + 4;
    }
    if !end || pos != b.len() {
        return Err("Invalid or trailing PNG data".into());
    }
    Ok((count, idat))
}
fn jpeg(b: &[u8], r: &mut Report, c: &AtomicBool) -> Result<(), String> {
    let mut p = 2;
    let mut count = 0;
    while p < b.len() {
        cancel(c)?;
        if b[p] != 0xff {
            return Err("Invalid JPEG marker".into());
        }
        while b.get(p) == Some(&0xff) {
            p += 1
        }
        let marker = *b.get(p).ok_or("Truncated JPEG marker")?;
        p += 1;
        if marker == 0xda || marker == 0xd9 {
            break;
        }
        if marker == 0x01 || matches!(marker, 0xd0..=0xd7) {
            continue;
        }
        let n = u16::from_be_bytes(
            b.get(p..p + 2)
                .ok_or("Truncated JPEG length")?
                .try_into()
                .unwrap(),
        ) as usize;
        if n < 2 {
            return Err("Invalid JPEG marker length".into());
        }
        let d = b.get(p + 2..p + n).ok_or("Truncated JPEG segment")?;
        count += 1;
        if count > 100_000 {
            return Err("Too many JPEG segments".into());
        }
        match marker {
            0xe0 if d.starts_with(b"JFIF\0") => info(r, "jfif"),
            0xe1 if d.starts_with(b"Exif\0\0") => {
                info(r, "exif");
                exif(d, r)
            }
            0xe1 if d.starts_with(b"http://ns.adobe.com/xap/1.0/\0") => info(r, "xmp"),
            0xe2 if d.starts_with(b"MPF\0") => return Err("Multi-picture JPEG unsupported".into()),
            0xe2 if d.starts_with(b"ICC_PROFILE\0") => info(r, "icc_profile"),
            0xed => info(r, "photoshop"),
            0xee => info(r, "adobe"),
            0xfe => info(r, "comment"),
            0xe0..=0xef => r.other_info_key_count += 1,
            _ => (),
        };
        p += n;
    }
    Ok(())
}
fn webp(b: &[u8], r: &mut Report, c: &AtomicBool) -> Result<(), String> {
    if b.len() < 12 || u32::from_le_bytes(b[4..8].try_into().unwrap()) as usize + 8 != b.len() {
        return Err("Invalid WebP container extent".into());
    }
    let mut p = 12;
    let mut count = 0;
    while p < b.len() {
        cancel(c)?;
        let h = b.get(p..p + 8).ok_or("Truncated WebP header")?;
        let n = u32::from_le_bytes(h[4..].try_into().unwrap()) as usize;
        let e = p.checked_add(8 + n).ok_or("WebP overflow")?;
        let d = b.get(p + 8..e).ok_or("Truncated WebP data")?;
        count += 1;
        if count > 100_000 {
            return Err("Too many WebP chunks".into());
        }
        match &h[..4] {
            b"ANIM" | b"ANMF" => return Err("Animated WebP unsupported".into()),
            b"VP8X" if d.first().is_some_and(|x| x & 2 != 0) => {
                return Err("Animated WebP unsupported".into())
            }
            b"EXIF" => {
                info(r, "exif");
                exif(d, r)
            }
            b"ICCP" => info(r, "icc_profile"),
            b"XMP " => info(r, "xmp"),
            b"VP8X" | b"VP8 " | b"VP8L" | b"ALPH" => (),
            _ => r.other_info_key_count += 1,
        }
        p = e + (n & 1);
    }
    if p != b.len() {
        return Err("Invalid WebP padding".into());
    }
    Ok(())
}
fn decode(
    b: &[u8],
    format: ImageFormat,
    c: &AtomicBool,
) -> Result<(RgbaImage, [u32; 2], String), String> {
    cancel(c)?;
    let mut reader = ImageReader::with_format(Cursor::new(b), format);
    let mut lim = image::Limits::default();
    lim.max_image_width = Some(MAX_SIDE);
    lim.max_image_height = Some(MAX_SIDE);
    lim.max_alloc = Some(512 * 1024 * 1024);
    reader.limits(lim);
    let mut d = reader
        .into_decoder()
        .map_err(|_| "Image could not be decoded")?;
    let (w, h) = d.dimensions();
    dims(w, h)?;
    let mode = format!("{:?}", d.color_type());
    let orientation = d
        .orientation()
        .map_err(|_| "Image orientation unsupported")?;
    let mut img = DynamicImage::from_decoder(d).map_err(|_| "Image could not be decoded")?;
    cancel(c)?;
    img.apply_orientation(orientation);
    Ok((img.into_rgba8(), [w, h], mode))
}
pub fn audit(path: &Path, c: &AtomicBool) -> Result<Audit, String> {
    cancel(c)?;
    let (mut f, m) = fileguard::open_regular(path, MAX_INPUT, true)?;
    let mut b = vec![];
    (&mut f)
        .take(MAX_INPUT + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Image read failed")?;
    if b.len() as u64 > MAX_INPUT || !fileguard::unchanged(path, &f, &m, b.len() as u64) {
        return Err("Source changed or exceeds limit".into());
    }
    let fmt = image::guess_format(&b).map_err(|_| "Unknown format")?;
    let mut r = Report {
        schema: 1,
        source_bytes: b.len() as u64,
        gps_present: Some(false),
        exif_structure_available: true,
        ..Report::default()
    };
    r.format = match fmt {
        ImageFormat::Png => {
            png_chunks(&b, &mut r, false, c)?;
            "PNG"
        }
        ImageFormat::Jpeg => {
            jpeg(&b, &mut r, c)?;
            "JPEG"
        }
        ImageFormat::WebP => {
            webp(&b, &mut r, c)?;
            "WEBP"
        }
        _ => return Err("Only PNG, JPEG and WebP supported".into()),
    }
    .into();
    let (img, source, mode) = decode(&b, fmt, c)?;
    r.source_pixels = source;
    r.source_mode = mode;
    r.decoded_pixels = [img.width(), img.height()];
    r.normalized_mode = "RGBA8".into();
    r.decoded_rgba_sha256 = pixels(&img, c)?;
    r.warnings=vec!["Fresh PNG preserves normalized RGBA8 pixels, not original bytes, bit depth, ICC or calibrated appearance.".into(),"Visible private information remains. Metadata detection is presence-only and not exhaustive.".into()];
    if !r.exif_structure_available {
        r.gps_present = None;
        r.warnings
            .push("EXIF structure incomplete; GPS presence unknown.".into());
    }
    Ok(Audit {
        image: img,
        report: r,
    })
}
fn save(path: &Path, b: &[u8]) -> Result<(), String> {
    if fileguard::remote(path) {
        return Err("Remote output unsupported".into());
    }
    let parent = path
        .parent()
        .filter(|x| !x.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    fileguard::ordinary_tree(parent)?;
    let mut t =
        tempfile::NamedTempFile::new_in(parent).map_err(|_| "Unable to create temporary output")?;
    t.write_all(b).map_err(|_| "Output write failed")?;
    t.as_file().sync_all().map_err(|_| "Output sync failed")?;
    t.persist_noclobber(path)
        .map_err(|_| "New output required")?;
    Ok(())
}
#[derive(Serialize, Debug)]
pub struct Export {
    pub format: &'static str,
    pub decoded_rgba_sha256: String,
    pub decoded_pixels_match: bool,
    pub bytes: u64,
    pub chunk_count: usize,
    pub idat_chunks: usize,
    pub only_ihdr_idat_iend: bool,
}
pub fn export(a: &Audit, path: &Path, confirm: bool, c: &AtomicBool) -> Result<Export, String> {
    if !confirm
        || !path
            .extension()
            .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    {
        return Err("Explicit conversion confirmation and new .png output required".into());
    }
    cancel(c)?;
    let mut b = vec![];
    image::codecs::png::PngEncoder::new(&mut b)
        .write_image(
            a.image.as_raw(),
            a.image.width(),
            a.image.height(),
            image::ExtendedColorType::Rgba8,
        )
        .map_err(|_| "PNG encoding failed")?;
    if b.len() as u64 > MAX_OUTPUT {
        return Err("Encoded output exceeds limit".into());
    }
    let (count, idat) = png_chunks(&b, &mut Report::default(), true, c)?;
    let (img, _, _) = decode(&b, ImageFormat::Png, c)?;
    let hash = pixels(&img, c)?;
    if hash != a.report.decoded_rgba_sha256 {
        return Err("PNG normalized pixels differ".into());
    }
    cancel(c)?;
    save(path, &b)?;
    Ok(Export {
        format: "PNG",
        decoded_rgba_sha256: hash,
        decoded_pixels_match: true,
        bytes: b.len() as u64,
        chunk_count: count,
        idat_chunks: idat,
        only_ihdr_idat_iend: true,
    })
}
pub fn report(r: &Report, path: &Path) -> Result<(), String> {
    save(
        path,
        &serde_json::to_vec_pretty(r).map_err(|_| "JSON failed")?,
    )
}

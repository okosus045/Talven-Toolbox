use image::{DynamicImage, ImageDecoder, ImageFormat, ImageReader, Limits};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, Metadata, OpenOptions},
    io::{Cursor, Read},
    path::Path,
};
type Result<T> = std::result::Result<T, String>;
pub fn real(m: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if m.file_attributes() & 0x400 != 0 {
            return false;
        }
    }
    !m.file_type().is_symlink()
}
fn same(a: &Metadata, b: &Metadata) -> bool {
    if !real(a) || !real(b) || a.len() != b.len() || a.modified().ok() != b.modified().ok() {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if a.dev() != b.dev() || a.ino() != b.ino() {
            return false;
        }
    }
    true
}
pub fn safe_child(root: &Path, path: &Path) -> bool {
    let Ok(relative) = path.strip_prefix(root) else {
        return false;
    };
    if !fs::symlink_metadata(root).is_ok_and(|m| m.is_dir() && real(&m)) {
        return false;
    }
    let mut at = root.to_path_buf();
    for component in relative.components() {
        let std::path::Component::Normal(name) = component else {
            return false;
        };
        at.push(name);
        if !fs::symlink_metadata(&at).is_ok_and(|m| real(&m)) {
            return false;
        }
    }
    true
}
pub fn read_bytes(path: &Path, max: u64) -> Result<(Vec<u8>, Metadata)> {
    let m = fs::symlink_metadata(path).map_err(|_| "Unavailable image")?;
    if !real(&m) || !m.is_file() || m.len() > max || m.len() == 0 {
        return Err("Unsupported, linked or oversized image".into());
    }
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        o.custom_flags(0x00200000);
    }
    let f = o.open(path).map_err(|_| "Cannot open image")?;
    let actual = f.metadata().map_err(|_| "Unavailable image")?;
    if !actual.is_file() || !same(&m, &actual) {
        return Err("Image changed before read".into());
    }
    let mut b = Vec::new();
    f.take(max + 1)
        .read_to_end(&mut b)
        .map_err(|_| "Cannot read image")?;
    if b.len() as u64 != m.len()
        || !same(
            &m,
            &fs::symlink_metadata(path).map_err(|_| "Image changed")?,
        )
    {
        return Err("Image changed during read".into());
    }
    Ok((b, m))
}
#[derive(Default, Debug)]
pub struct Tags {
    pub date: Option<String>,
    pub offset: Option<String>,
    pub camera: bool,
    pub any_date: bool,
}
pub fn tags(b: &[u8]) -> Tags {
    let b = b.strip_prefix(b"Exif\0\0").unwrap_or(b);
    let Some(little) = (match b.get(..2) {
        Some(b"II") => Some(true),
        Some(b"MM") => Some(false),
        _ => None,
    }) else {
        return Tags::default();
    };
    let num = |o: usize, n: usize| {
        read_int(b, o, n, little)
            .ok()
            .and_then(|v| usize::try_from(v).ok())
    };
    if num(2, 2) != Some(42) {
        return Tags::default();
    }
    let mut t = Tags::default();
    let mut next = num(4, 4);
    for _ in 0..2 {
        let Some(off) = next.take() else { break };
        if off == 0 {
            break;
        }
        let Some(n) = num(off, 2) else { break };
        if n > 4096 {
            break;
        }
        for i in 0..n {
            let Some(o) = off.checked_add(2 + i * 12) else {
                break;
            };
            let Some(tag) = num(o, 2) else { break };
            let typ = num(o + 2, 2);
            let len = num(o + 4, 4).unwrap_or(0);
            if tag == 34665 && typ == Some(4) && len == 1 {
                next = num(o + 8, 4);
                continue;
            }
            if !matches!(tag, 271 | 272 | 306 | 36867 | 36881)
                || typ != Some(2)
                || len == 0
                || len > 1024
            {
                continue;
            }
            let start = if len <= 4 { Some(o + 8) } else { num(o + 8, 4) };
            let Some(s) = start
                .and_then(|x| x.checked_add(len).and_then(|end| b.get(x..end)))
                .and_then(|x| std::str::from_utf8(x).ok())
                .map(|x| x.trim_end_matches('\0').to_string())
            else {
                continue;
            };
            if s.is_empty() {
                continue;
            }
            match tag {
                271 | 272 => t.camera = true,
                306 => t.any_date = true,
                36867 => {
                    t.date = Some(s);
                    t.any_date = true
                }
                36881 => t.offset = Some(s),
                _ => {}
            }
        }
    }
    t
}
fn skip_subblocks(bytes: &[u8], i: &mut usize) -> Result<()> {
    loop {
        let n = *bytes.get(*i).ok_or("Truncated GIF block")? as usize;
        *i += 1;
        if n == 0 {
            return Ok(());
        }
        *i = i.checked_add(n).ok_or("GIF size overflow")?;
        if *i > bytes.len() {
            return Err("Truncated GIF block".into());
        }
    }
}
fn static_gif(b: &[u8]) -> Result<()> {
    if b.len() < 13 {
        return Err("Truncated GIF".into());
    }
    let mut i = 13usize;
    if b[10] & 0x80 != 0 {
        i += 3 * (1usize << (1 + (b[10] & 7)));
    }
    let mut frames = 0;
    loop {
        match b.get(i).copied() {
            Some(0x3b) => {
                return if frames == 1 {
                    Ok(())
                } else {
                    Err("GIF has no single image".into())
                }
            }
            Some(0x21) => {
                i += 2;
                skip_subblocks(b, &mut i)?;
            }
            Some(0x2c) => {
                frames += 1;
                if frames > 1 {
                    return Err("Multi-frame images are not supported".into());
                }
                let packed = *b.get(i + 9).ok_or("Truncated GIF image descriptor")?;
                i += 10;
                if packed & 0x80 != 0 {
                    i += 3 * (1usize << (1 + (packed & 7)));
                }
                i += 1;
                skip_subblocks(b, &mut i)?;
            }
            _ => return Err("Malformed or truncated GIF".into()),
        }
    }
}
fn read_int(b: &[u8], offset: usize, n: usize, little: bool) -> Result<u64> {
    let p = b
        .get(offset..offset.checked_add(n).ok_or("Invalid TIFF offset")?)
        .ok_or("Truncated TIFF")?;
    let mut v = 0u64;
    for x in if little {
        p.iter().rev().copied().collect::<Vec<_>>()
    } else {
        p.to_vec()
    } {
        v = (v << 8) | x as u64;
    }
    Ok(v)
}
fn static_tiff(b: &[u8]) -> Result<()> {
    let little = match b.get(..2) {
        Some(b"II") => true,
        Some(b"MM") => false,
        _ => return Err("Invalid TIFF byte order".into()),
    };
    let magic = read_int(b, 2, 2, little)?;
    let (offset, count_size, entry_size, next_size) = if magic == 42 {
        (read_int(b, 4, 4, little)?, 2usize, 12usize, 4usize)
    } else if magic == 43 && read_int(b, 4, 2, little)? == 8 && read_int(b, 6, 2, little)? == 0 {
        (read_int(b, 8, 8, little)?, 8, 20, 8)
    } else {
        return Err("Unsupported TIFF header".into());
    };
    let offset = usize::try_from(offset).map_err(|_| "Invalid TIFF offset")?;
    if offset == 0 {
        return Err("TIFF has no image".into());
    }
    let count = usize::try_from(read_int(b, offset, count_size, little)?)
        .map_err(|_| "Invalid TIFF count")?;
    let next = offset
        .checked_add(count_size)
        .and_then(|v| count.checked_mul(entry_size).and_then(|n| v.checked_add(n)))
        .ok_or("Invalid TIFF bounds")?;
    if read_int(b, next, next_size, little)? != 0 {
        return Err("Multi-frame TIFF is not supported".into());
    }
    Ok(())
}
fn png_chunks<'a>(b: &'a [u8], mut f: impl FnMut(&[u8], &'a [u8]) -> Result<()>) -> Result<()> {
    let mut i = 8usize;
    loop {
        let header = b.get(i..i + 8).ok_or("Truncated PNG chunk")?;
        let n = u32::from_be_bytes(header[..4].try_into().unwrap()) as usize;
        let end = (i + 8).checked_add(n).ok_or("Invalid PNG size")?;
        let data = b.get(i + 8..end).ok_or("Truncated PNG chunk")?;
        if b.get(end..end + 4).is_none() {
            return Err("Truncated PNG CRC".into());
        }
        f(&header[4..8], data)?;
        i = end + 4;
        if &header[4..8] == b"IEND" {
            return Ok(());
        }
    }
}
fn webp_static(b: &[u8]) -> Result<()> {
    let mut i = 12usize;
    while i + 8 <= b.len() {
        let name = &b[i..i + 4];
        let n = u32::from_le_bytes(b[i + 4..i + 8].try_into().unwrap()) as usize;
        let end = (i + 8).checked_add(n).ok_or("Invalid WebP size")?;
        let data = b.get(i + 8..end).ok_or("Truncated WebP chunk")?;
        if name == b"ANIM"
            || name == b"ANMF"
            || (name == b"VP8X" && data.first().is_some_and(|x| x & 2 != 0))
        {
            return Err("Animated WebP is not supported".into());
        }
        i = end + (n % 2);
    }
    Ok(())
}
fn jpeg_segments(b: &[u8], mut f: impl FnMut(u8, &[u8]) -> Result<()>) -> Result<()> {
    let mut i = 2usize;
    while i < b.len() {
        if b[i] != 0xff {
            return Err("Malformed JPEG marker".into());
        }
        while b.get(i) == Some(&0xff) {
            i += 1;
        }
        let marker = *b.get(i).ok_or("Truncated JPEG")?;
        i += 1;
        if marker == 0xda || marker == 0xd9 {
            return Ok(());
        }
        if marker == 0x01 || matches!(marker, 0xd0..=0xd7) {
            continue;
        }
        let len = u16::from_be_bytes(
            b.get(i..i + 2)
                .ok_or("Truncated JPEG marker")?
                .try_into()
                .unwrap(),
        ) as usize;
        if len < 2 {
            return Err("Malformed JPEG segment".into());
        }
        let end = i.checked_add(len).ok_or("Invalid JPEG bounds")?;
        let data = b.get(i + 2..end).ok_or("Truncated JPEG segment")?;
        f(marker, data)?;
        i = end;
    }
    Ok(())
}

#[allow(dead_code)]
pub struct Loaded {
    pub image: Option<DynamicImage>,
    pub dimensions: (u32, u32),
    pub format: String,
    pub tags: Tags,
    pub sha: String,
    pub metadata: Metadata,
}
pub fn load(
    path: &Path,
    max_bytes: u64,
    max_pixels: u64,
    journey: bool,
    decode: bool,
) -> Result<Loaded> {
    let (b, metadata) = read_bytes(path, max_bytes)?;
    let format = image::guess_format(&b).map_err(|_| "Unsupported or damaged image")?;
    let name = match format {
        ImageFormat::Jpeg => {
            if journey {
                jpeg_segments(&b, |m, d| {
                    if m == 0xe2 && d.starts_with(b"MPF\0") {
                        Err("Multi-picture JPEG".into())
                    } else {
                        Ok(())
                    }
                })?;
            }
            "JPEG"
        }
        ImageFormat::Png => {
            if journey {
                png_chunks(&b, |n, _| {
                    if n == b"acTL" {
                        Err("Animated PNG".into())
                    } else {
                        Ok(())
                    }
                })?;
            }
            "PNG"
        }
        ImageFormat::Gif if journey => {
            static_gif(&b)?;
            "GIF"
        }
        ImageFormat::WebP => {
            if journey {
                webp_static(&b)?;
            }
            "WEBP"
        }
        ImageFormat::Bmp => "BMP",
        ImageFormat::Tiff => {
            if journey {
                static_tiff(&b)?;
            }
            "TIFF"
        }
        _ => return Err("Unsupported decoder format".into()),
    };
    let mut r = ImageReader::with_format(Cursor::new(&b), format);
    let mut limits = Limits::default();
    limits.max_image_width = Some(32768);
    limits.max_image_height = Some(32768);
    limits.max_alloc = Some(512 * 1024 * 1024);
    r.limits(limits);
    let mut d = r.into_decoder().map_err(|_| "Damaged or oversized image")?;
    let (w, h) = d.dimensions();
    if w == 0 || h == 0 || u64::from(w) * u64::from(h) > max_pixels {
        return Err("Pixel limit exceeded".into());
    }
    let t = if format == ImageFormat::Tiff {
        tags(&b)
    } else {
        d.exif_metadata()
            .ok()
            .flatten()
            .map(|x| tags(&x))
            .unwrap_or_default()
    };
    let orientation = d
        .orientation()
        .unwrap_or(image::metadata::Orientation::NoTransforms);
    let im = if decode {
        let mut im = DynamicImage::from_decoder(d).map_err(|_| "Damaged or unsupported image")?;
        im.apply_orientation(orientation);
        Some(im)
    } else {
        None
    };
    let dimensions = im
        .as_ref()
        .map(|x| (x.width(), x.height()))
        .unwrap_or((w, h));
    Ok(Loaded {
        image: im,
        dimensions,
        format: name.into(),
        tags: t,
        sha: if journey {
            format!("{:x}", Sha256::digest(&b))
        } else {
            String::new()
        },
        metadata,
    })
}

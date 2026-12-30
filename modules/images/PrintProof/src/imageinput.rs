use crate::Result;
use image::{metadata::Orientation, DynamicImage, ImageDecoder, ImageFormat, ImageReader, Limits};
use std::{
    fs::{self, File, Metadata},
    io::{Cursor, Read},
    path::Path,
};
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Signature(Vec<u64>);
pub fn sig(m: &Metadata) -> Signature {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        Signature(vec![
            m.dev(),
            m.ino(),
            m.len(),
            m.mtime() as u64,
            m.mtime_nsec() as u64,
            m.ctime() as u64,
            m.ctime_nsec() as u64,
        ])
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        Signature(vec![
            m.file_size(),
            m.last_write_time(),
            m.creation_time(),
            m.file_attributes() as u64,
        ])
    }
    #[cfg(not(any(unix, windows)))]
    {
        Signature(vec![
            m.len(),
            m.modified()
                .ok()
                .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                .map(|x| x.as_nanos() as u64)
                .unwrap_or(0),
        ])
    }
}
pub fn source_stat(path: &Path, max_bytes: u64) -> Result<(Signature, u64)> {
    let m = fs::metadata(path).map_err(|_| "Cannot read selected image")?;
    if !m.is_file() || m.len() == 0 || m.len() > max_bytes {
        return Err("Choose a regular nonempty image within byte limit".into());
    }
    Ok((sig(&m), m.len()))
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
    pub image: DynamicImage,
    pub source_format: String,
    pub raw_size: (u32, u32),
    pub orientation: Orientation,
    pub exif: Option<Vec<u8>>,
    pub icc: Option<Vec<u8>>,
    pub dpi: Option<(f64, f64)>,
    pub source_bytes: u64,
    pub signature: Signature,
    pub cmyk: bool,
}
pub fn open_image(
    path: &Path,
    max_bytes: u64,
    max_pixels: u64,
    max_side: u32,
    keep: bool,
) -> Result<Loaded> {
    let (signature, source_bytes) = source_stat(path, max_bytes)?;
    let mut bytes = Vec::new();
    File::open(path)
        .map_err(|_| "Cannot read image")?
        .take(max_bytes + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "Cannot read image")?;
    if bytes.len() as u64 != source_bytes {
        return Err("Image changed while reading".into());
    }
    let format = image::guess_format(&bytes).map_err(|_| "Unsupported or damaged image")?;
    let mut dpi = None;
    let mut cmyk = false;
    let name = match format {
        ImageFormat::Jpeg => {
            jpeg_segments(&bytes, |m, d| {
                if m == 0xe2 && d.starts_with(b"MPF\0") {
                    return Err("Multi-picture JPEG is not supported".into());
                }
                if m == 0xe0 && d.starts_with(b"JFIF\0") && d.len() >= 12 {
                    let unit = d[7];
                    let x = u16::from_be_bytes([d[8], d[9]]) as f64;
                    let y = u16::from_be_bytes([d[10], d[11]]) as f64;
                    if unit == 1 && x > 0. && y > 0. {
                        dpi = Some((x, y));
                    } else if unit == 2 && x > 0. && y > 0. {
                        dpi = Some((x * 2.54, y * 2.54));
                    }
                }
                if matches!(m,0xc0..=0xc3|0xc5..=0xc7|0xc9..=0xcb|0xcd..=0xcf)
                    && d.get(5) == Some(&4)
                {
                    cmyk = true;
                }
                Ok(())
            })?;
            "JPEG"
        }
        ImageFormat::Png => {
            png_chunks(&bytes, |name, d| {
                if name == b"acTL" {
                    return Err("Animated PNG is not supported".into());
                }
                if name == b"pHYs" && d.len() == 9 && d[8] == 1 {
                    let x = u32::from_be_bytes(d[..4].try_into().unwrap()) as f64 * 0.0254;
                    let y = u32::from_be_bytes(d[4..8].try_into().unwrap()) as f64 * 0.0254;
                    if x > 0. && y > 0. {
                        dpi = Some((x, y));
                    }
                }
                Ok(())
            })?;
            "PNG"
        }
        ImageFormat::Gif => {
            static_gif(&bytes)?;
            "GIF"
        }
        ImageFormat::WebP => {
            webp_static(&bytes)?;
            "WEBP"
        }
        ImageFormat::Bmp => "BMP",
        ImageFormat::Tiff => {
            static_tiff(&bytes)?;
            "TIFF"
        }
        _ => {
            return Err("Unsupported input format; choose JPEG, PNG, GIF, WebP, BMP or TIFF".into())
        }
    };
    let mut reader = ImageReader::with_format(Cursor::new(&bytes), format);
    let mut limits = Limits::default();
    limits.max_image_width = Some(max_side);
    limits.max_image_height = Some(max_side);
    limits.max_alloc = Some(512 * 1024 * 1024);
    reader.limits(limits);
    let mut decoder = reader
        .into_decoder()
        .map_err(|_| "Image damaged or exceeds decoder limits")?;
    let raw_size = decoder.dimensions();
    if raw_size.0 == 0
        || raw_size.1 == 0
        || raw_size.0 > max_side
        || raw_size.1 > max_side
        || raw_size.0 as u64 * raw_size.1 as u64 > max_pixels
    {
        return Err("Image exceeds pixel or dimension limit".into());
    }
    let orientation = decoder
        .orientation()
        .map_err(|_| "Could not read image orientation")?;
    let icc = decoder
        .icc_profile()
        .ok()
        .flatten()
        .filter(|v| v.len() <= 2 * 1024 * 1024);
    let exif = if keep {
        decoder
            .exif_metadata()
            .ok()
            .flatten()
            .filter(|v| v.len() <= 2 * 1024 * 1024)
            .map(|mut v| {
                let _ = Orientation::remove_from_exif_chunk(&mut v);
                v
            })
    } else {
        None
    };
    let mut image =
        DynamicImage::from_decoder(decoder).map_err(|_| "Image damaged or unsupported")?;
    image.apply_orientation(orientation);
    if source_stat(path, max_bytes)?.0 != signature {
        return Err("Source file changed while reading image".into());
    }
    Ok(Loaded {
        image,
        source_format: name.into(),
        raw_size,
        orientation,
        exif,
        icc,
        dpi: dpi.filter(|(x, y)| *x <= 100_000. && *y <= 100_000.),
        source_bytes,
        signature,
        cmyk,
    })
}

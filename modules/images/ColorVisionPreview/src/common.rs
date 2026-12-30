use crate::Result;
use image::{DynamicImage, Rgb, RgbImage};
use std::{
    fs::OpenOptions,
    io::{BufWriter, Write},
    path::Path,
};
pub fn load(path: &Path) -> Result<RgbImage> {
    let im =
        crate::imageinput::open_image(path, 400 * 1024 * 1024, 24_000_000, 12000, false)?.image;
    Ok(clean(im))
}
pub fn clean(im: DynamicImage) -> RgbImage {
    match im {
        DynamicImage::ImageRgb8(x) => x,
        other => {
            let src = other.into_rgba8();
            RgbImage::from_fn(src.width(), src.height(), |x, y| {
                let v = src.get_pixel(x, y);
                let a = v[3] as u32;
                Rgb(std::array::from_fn(|c| {
                    ((v[c] as u32 * a + 255 * (255 - a) + 127) / 255) as u8
                }))
            })
        }
    }
}
pub fn new_file(path: &Path) -> Result<std::fs::File> {
    let mut o = OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    Ok(o.open(path)?)
}
pub fn write_png(im: &RgbImage, path: &Path) -> Result<()> {
    use image::ImageEncoder;
    if !path
        .extension()
        .and_then(|e| e.to_str())
        .is_some_and(|s| s.eq_ignore_ascii_case("png"))
    {
        return Err("Choose a new PNG filename".into());
    }
    let mut b = BufWriter::new(new_file(path)?);
    image::codecs::png::PngEncoder::new(&mut b).write_image(
        im.as_raw(),
        im.width(),
        im.height(),
        image::ExtendedColorType::Rgb8,
    )?;
    b.flush()?;
    b.get_ref().sync_all()?;
    Ok(())
}
pub fn bound(im: &RgbImage) -> Result<()> {
    if im.width() == 0
        || im.height() == 0
        || im.width() > 12000
        || im.height() > 12000
        || im.width() as u64 * im.height() as u64 > 24_000_000
    {
        return Err("Image exceeds dimensions limit".into());
    }
    Ok(())
}

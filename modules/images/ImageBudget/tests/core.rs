use image::{DynamicImage, ImageEncoder, RgbImage, Rgba, RgbaImage};
use imagebudget::*;
use std::{fs, path::PathBuf, sync::atomic::AtomicBool, time::Duration};
struct Fixture {
    d: tempfile::TempDir,
    p: PathBuf,
}
impl Fixture {
    fn rgb(w: u32, h: u32) -> Self {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("source.png");
        let mut im = RgbImage::new(w, h);
        let mut seed = 1234567u32;
        for pixel in im.pixels_mut() {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            *pixel = image::Rgb([(seed >> 24) as u8, (seed >> 16) as u8, (seed >> 8) as u8]);
        }
        im.save(&p).unwrap();
        Self { d, p }
    }
    fn alpha() -> Self {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("alpha.png");
        RgbaImage::from_pixel(30, 20, Rgba([10, 20, 30, 100]))
            .save(&p)
            .unwrap();
        Self { d, p }
    }
}
fn options(format: &str, target: u64) -> Options {
    Options {
        format: format.into(),
        target_bytes: target,
        ..Options::default()
    }
}
#[test]
fn fit_aspect() {
    assert_eq!(fit(400, 200, 100, 100), (100, 50));
    assert_eq!(fit(1, 1000, 1, 10), (1, 10));
    assert_eq!(fit(100, 50, 1000, 1000), (100, 50));
}
#[test]
fn validation() {
    assert!(validate(&options("png", 0)).is_err());
    assert!(validate(&Options {
        quality_min: 96,
        ..Options::default()
    })
    .is_err());
    assert!(validate(&Options {
        matte: Some("bad".into()),
        ..Options::default()
    })
    .is_err());
}
#[test]
fn jpeg_budget() {
    let f = Fixture::rgb(300, 200);
    let before = fs::read(&f.p).unwrap();
    let p = make_preview(&f.p, &options("jpeg", 15000), None).unwrap();
    assert!(p.data.len() <= 15000);
    assert_eq!(fs::read(f.p).unwrap(), before);
    assert!(p.report.jpeg_quality.is_some());
}
#[test]
fn jpeg_resize() {
    let f = Fixture::rgb(400, 300);
    let o = Options {
        quality_min: 80,
        quality_max: 80,
        ..options("jpeg", 2000)
    };
    let p = make_preview(&f.p, &o, None).unwrap();
    assert!(p.report.resized);
    assert!(p.data.len() <= 2000);
}
#[test]
fn png_lossless_rgba() {
    let f = Fixture::alpha();
    let p = make_preview(&f.p, &options("png", 10000), None).unwrap();
    let a = image::open(&f.p).unwrap().into_rgba8();
    let b = image::load_from_memory(&p.data).unwrap().into_rgba8();
    assert_eq!(a, b);
}
#[test]
fn png_downscale() {
    let f = Fixture::rgb(300, 200);
    let p = make_preview(&f.p, &options("png", 10000), None).unwrap();
    assert!(p.report.resized);
    assert!(p.data.len() <= 10000);
}
#[test]
fn alpha_matte() {
    let f = Fixture::alpha();
    assert!(make_preview(&f.p, &options("jpeg", 10000), None).is_err());
    let p = make_preview(
        &f.p,
        &Options {
            matte: Some("#ffffff".into()),
            ..options("jpeg", 10000)
        },
        None,
    )
    .unwrap();
    assert!(p.report.source_transparency);
    assert_eq!(p.report.matte.as_deref(), Some("#ffffff"));
}
#[test]
fn impossible() {
    let f = Fixture::rgb(100, 100);
    assert!(make_preview(&f.p, &options("jpeg", 1), None).is_err());
}
#[test]
fn keep_dimensions() {
    let f = Fixture::rgb(300, 200);
    assert!(make_preview(
        &f.p,
        &Options {
            keep_dimensions: true,
            ..options("png", 100)
        },
        None
    )
    .is_err());
}
#[test]
fn dimension_cap() {
    let f = Fixture::rgb(100, 50);
    let p = make_preview(
        &f.p,
        &Options {
            max_width: 40,
            max_height: 40,
            ..options("jpeg", 10000)
        },
        None,
    )
    .unwrap();
    assert_eq!(p.report.output_dimensions, (40, 20));
}
fn exif() -> Vec<u8> {
    vec![
        0x49, 0x49, 42, 0, 8, 0, 0, 0, 1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, 6, 0, 0, 0, 0, 0, 0, 0,
    ]
}
fn oriented() -> Fixture {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("orient.jpg");
    let mut bytes = vec![];
    let mut enc = image::codecs::jpeg::JpegEncoder::new(&mut bytes);
    enc.set_exif_metadata(exif()).unwrap();
    enc.encode_image(&RgbImage::new(40, 20)).unwrap();
    fs::write(&p, bytes).unwrap();
    Fixture { d, p }
}
#[test]
fn orientation_strip() {
    let f = oriented();
    let p = make_preview(&f.p, &options("jpeg", 10000), None).unwrap();
    assert_eq!(p.report.oriented_dimensions, (20, 40));
    assert_eq!(p.report.output_dimensions, (20, 40));
    assert!(!p.data.windows(6).any(|s| s == b"Exif\0\0"));
}
#[test]
fn metadata_keep() {
    let f = oriented();
    let p = make_preview(
        &f.p,
        &Options {
            keep_metadata: true,
            ..options("jpeg", 10000)
        },
        None,
    )
    .unwrap();
    assert!(p.report.supported_metadata_kept.contains(&"EXIF".into()));
    assert!(p.data.windows(6).any(|s| s == b"Exif\0\0"));
    let dest = f.d.path().join("saved.jpg");
    save_new(&f.p, &dest, &p).unwrap();
    let q = make_preview(&dest, &options("png", 10000), None).unwrap();
    assert_eq!(q.report.oriented_dimensions, (20, 40));
}
#[test]
fn png_text_stripped() {
    let d = tempfile::tempdir().unwrap();
    let source = d.path().join("text.png");
    let mut buffer = vec![];
    {
        let mut enc = png::Encoder::new(&mut buffer, 2, 2);
        enc.set_color(png::ColorType::Rgb);
        enc.set_depth(png::BitDepth::Eight);
        enc.add_text_chunk("Private".into(), "SYNTHETIC_PRIVATE_TEXT".into())
            .unwrap();
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&[0; 12]).unwrap();
    }
    fs::write(&source, buffer).unwrap();
    let p = make_preview(&source, &options("png", 10000), None).unwrap();
    assert!(!p
        .data
        .windows(b"SYNTHETIC_PRIVATE_TEXT".len())
        .any(|x| x == b"SYNTHETIC_PRIVATE_TEXT"));
}
#[test]
fn grayscale16() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("depth.png");
    let im = image::ImageBuffer::<image::Luma<u16>, Vec<u16>>::from_raw(
        2,
        2,
        vec![0, 1234, 32768, 65535],
    )
    .unwrap();
    DynamicImage::ImageLuma16(im.clone()).save(&p).unwrap();
    let result = make_preview(&p, &options("png", 10000), None).unwrap();
    assert_eq!(
        image::load_from_memory(&result.data).unwrap().into_luma16(),
        im
    );
    assert!(make_preview(&p, &options("jpeg", 10000), None).is_err());
}
#[test]
fn animated() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("anim.gif");
    let mut enc = image::codecs::gif::GifEncoder::new(fs::File::create(&p).unwrap());
    enc.encode_frames(vec![
        image::Frame::new(RgbaImage::new(2, 2)),
        image::Frame::new(RgbaImage::new(2, 2)),
    ])
    .unwrap();
    drop(enc);
    assert!(make_preview(&p, &options("png", 10000), None).is_err());
}
#[test]
fn pixel_limit() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("huge.png");
    let mut bytes = vec![];
    {
        let mut enc = png::Encoder::new(&mut bytes, 9000, 1);
        enc.set_color(png::ColorType::Grayscale);
        enc.set_depth(png::BitDepth::Eight);
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&vec![0; 9000]).unwrap();
    }
    fs::write(&p, bytes).unwrap();
    assert!(make_preview(&p, &options("png", 10000), None).is_err());
}
#[test]
fn bad_image() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("bad.png");
    fs::write(&p, b"bad").unwrap();
    assert!(make_preview(&p, &options("png", 10000), None).is_err());
}
#[test]
fn exact_save() {
    let f = Fixture::rgb(50, 50);
    let preview = make_preview(&f.p, &options("jpeg", 10000), None).unwrap();
    let dest = f.d.path().join("result.jpg");
    save_new(&f.p, &dest, &preview).unwrap();
    assert_eq!(fs::read(&dest).unwrap(), preview.data);
    assert!(save_new(&f.p, &dest, &preview).is_err());
    assert!(save_new(&f.p, &f.d.path().join("wrong.png"), &preview).is_err());
}
#[test]
fn source_refused() {
    let f = Fixture::rgb(50, 50);
    let p = make_preview(&f.p, &options("png", 10000), None).unwrap();
    assert!(save_new(&f.p, &f.p, &p).is_err());
    fs::write(&f.p, b"changed").unwrap();
    assert!(save_new(&f.p, &f.d.path().join("out.png"), &p).is_err());
}
#[test]
fn actual_worker() {
    let f = Fixture::rgb(80, 60);
    let p = run_worker(
        std::path::Path::new(env!("CARGO_BIN_EXE_imagebudget")),
        &f.p,
        &options("jpeg", 5000),
        None,
        Duration::from_secs(10),
    )
    .unwrap();
    assert_eq!(p.data.len() as u64, p.report.output_bytes);
}
#[test]
fn worker_timeout() {
    let f = Fixture::rgb(80, 60);
    assert!(run_worker(
        std::path::Path::new(env!("CARGO_BIN_EXE_imagebudget")),
        &f.p,
        &options("jpeg", 5000),
        None,
        Duration::ZERO
    )
    .unwrap_err()
    .contains("timed out"));
}
#[test]
fn cancelled() {
    let f = Fixture::rgb(80, 60);
    let c = AtomicBool::new(true);
    assert!(run_worker(
        std::path::Path::new(env!("CARGO_BIN_EXE_imagebudget")),
        &f.p,
        &options("jpeg", 5000),
        Some(&c),
        Duration::from_secs(10)
    )
    .unwrap_err()
    .contains("cancelled"));
}
#[test]
fn cli() {
    let f = Fixture::rgb(60, 40);
    let bin = env!("CARGO_BIN_EXE_imagebudget");
    let p = std::process::Command::new(bin)
        .args([
            "preview",
            "--input",
            f.p.to_str().unwrap(),
            "--format",
            "jpeg",
            "--target-bytes",
            "5000",
        ])
        .output()
        .unwrap();
    assert!(p.status.success(), "{}", String::from_utf8_lossy(&p.stderr));
    assert_eq!(fs::read_dir(f.d.path()).unwrap().count(), 1);
    let dest = f.d.path().join("out.jpg");
    let r = std::process::Command::new(bin)
        .args([
            "convert",
            "--input",
            f.p.to_str().unwrap(),
            "--format",
            "jpeg",
            "--target-bytes",
            "5000",
            "--output",
            dest.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{}", String::from_utf8_lossy(&r.stderr));
    assert!(dest.exists());
}
#[test]
fn palette_transparency() {
    let d = tempfile::tempdir().unwrap();
    let path = d.path().join("palette.png");
    let mut raw = vec![];
    {
        let mut enc = png::Encoder::new(&mut raw, 2, 1);
        enc.set_color(png::ColorType::Indexed);
        enc.set_depth(png::BitDepth::Eight);
        enc.set_palette(vec![255, 0, 0, 0, 255, 0]);
        enc.set_trns(vec![0, 255]);
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&[0, 1]).unwrap();
    }
    fs::write(&path, raw).unwrap();
    let p = make_preview(&path, &options("png", 10000), None).unwrap();
    let alpha = image::load_from_memory(&p.data).unwrap().into_rgba8();
    assert_eq!(alpha.get_pixel(0, 0).0[3], 0);
    assert_eq!(alpha.get_pixel(1, 0).0[3], 255);
}
#[test]
fn rgb_transparency() {
    let d = tempfile::tempdir().unwrap();
    let path = d.path().join("rgb.png");
    let mut raw = vec![];
    {
        let mut enc = png::Encoder::new(&mut raw, 2, 1);
        enc.set_color(png::ColorType::Rgb);
        enc.set_depth(png::BitDepth::Eight);
        enc.set_trns(vec![0, 255, 0, 0, 0, 0]);
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&[255, 0, 0, 0, 255, 0]).unwrap();
    }
    fs::write(&path, raw).unwrap();
    let p = make_preview(&path, &options("png", 10000), None).unwrap();
    let im = image::load_from_memory(&p.data).unwrap().into_rgba8();
    assert_eq!(im.get_pixel(0, 0).0[3], 0);
    assert_eq!(im.get_pixel(1, 0).0[3], 255);
}
#[test]
fn dpi_metadata() {
    let d = tempfile::tempdir().unwrap();
    let path = d.path().join("density.png");
    let mut bytes = vec![];
    {
        let mut enc = png::Encoder::new(&mut bytes, 2, 2);
        enc.set_color(png::ColorType::Rgb);
        enc.set_depth(png::BitDepth::Eight);
        enc.set_pixel_dims(Some(png::PixelDimensions {
            xppu: 11811,
            yppu: 11811,
            unit: png::Unit::Meter,
        }));
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&[0; 12]).unwrap();
    }
    fs::write(&path, bytes).unwrap();
    let p = make_preview(
        &path,
        &Options {
            keep_metadata: true,
            ..options("png", 10000)
        },
        None,
    )
    .unwrap();
    assert!(p.report.supported_metadata_kept.contains(&"DPI".into()));
    let reader = png::Decoder::new(std::io::Cursor::new(p.data))
        .read_info()
        .unwrap();
    assert_eq!(reader.info().pixel_dims.unwrap().xppu, 11811);
    let p = make_preview(&path, &options("png", 10000), None).unwrap();
    let reader = png::Decoder::new(std::io::Cursor::new(p.data))
        .read_info()
        .unwrap();
    assert!(reader.info().pixel_dims.is_none());
}
#[test]
fn static_gif() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("static.gif");
    let mut enc = image::codecs::gif::GifEncoder::new(fs::File::create(&p).unwrap());
    enc.encode_frames(vec![image::Frame::new(RgbaImage::new(2, 2))])
        .unwrap();
    drop(enc);
    assert_eq!(
        make_preview(&p, &options("png", 10000), None)
            .unwrap()
            .report
            .output_dimensions,
        (2, 2)
    );
}
#[test]
fn tampered_preview_refused() {
    let f = Fixture::rgb(20, 20);
    let mut p = make_preview(&f.p, &options("jpeg", 10000), None).unwrap();
    p.data[10] ^= 1;
    let dest = f.d.path().join("tampered.jpg");
    assert!(save_new(&f.p, &dest, &p).is_err());
    assert!(!dest.exists());
}

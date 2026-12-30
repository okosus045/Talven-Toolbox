use colorvisionpreview::*;
use image::{ImageEncoder, Rgb, RgbImage, Rgba, RgbaImage};
#[test]
fn identity_matrix() {
    for m in MODES {
        assert_eq!(
            matrix(m, 0).unwrap(),
            [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]]
        );
        let end = matrix(m, 100).unwrap();
        let half = matrix(m, 50).unwrap();
        for i in 0..3 {
            for j in 0..3 {
                assert!(
                    (half[i][j] - (end[i][j] + if i == j { 1. } else { 0. }) / 2.).abs() < 1e-12
                )
            }
        }
    }
}
#[test]
fn transfer() {
    assert!((decode(0.5) - 0.21404114).abs() < 1e-7);
    assert_eq!(encode(0.2141), 128);
    assert_eq!(encode(-1.), 0);
    assert_eq!(encode(2.), 255);
    for i in 0..=255u8 {
        assert_eq!(encode(decode(i as f64 / 255.)), i)
    }
}
#[test]
fn endpoints() {
    assert_eq!(
        transform_color([255, 0, 0], "protan", 100).unwrap(),
        [109, 95, 0]
    );
    assert_eq!(
        transform_color([255, 0, 0], "deutan", 100).unwrap(),
        [163, 144, 0]
    );
    assert_eq!(
        transform_color([255, 0, 0], "tritan", 100).unwrap(),
        [255, 0, 15]
    )
}
#[test]
fn neutral() {
    for m in MODES {
        for a in [0, 25, 100] {
            for v in [0, 1, 32, 128, 200, 255] {
                assert!(transform_color([v; 3], m, a)
                    .unwrap()
                    .iter()
                    .all(|c| c.abs_diff(v) <= 1))
            }
        }
    }
}
#[test]
fn pixel_parity() {
    let im = RgbImage::from_fn(20, 30, |x, y| {
        Rgb([
            (x * 17 + y * 3) as u8,
            (x * 11 + y * 13) as u8,
            (x * 7 + y * 31) as u8,
        ])
    });
    let before = im.clone();
    for m in MODES {
        for a in [0, 37, 100] {
            let r = simulate(&im, m, a, &|| false).unwrap();
            for (p, q) in im.pixels().zip(r.pixels()) {
                assert_eq!(transform_color(p.0, m, a).unwrap(), q.0)
            }
        }
    }
    assert_eq!(im, before)
}
#[test]
fn alpha_metadata() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("input.png");
    let out = d.path().join("new.png");
    let mut im = RgbaImage::from_pixel(10, 10, Rgba([255, 0, 255, 0]));
    im.put_pixel(1, 1, Rgba([255, 0, 0, 255]));
    im.save(&p).unwrap();
    let bytes = std::fs::read(&p).unwrap();
    let r = simulate(&load(&p).unwrap(), "protan", 100, &|| false).unwrap();
    export(&r, &out).unwrap();
    assert_eq!(*r.get_pixel(0, 0), Rgb([255; 3]));
    assert_eq!(*r.get_pixel(1, 1), Rgb([109, 95, 0]));
    assert_eq!(image::open(&out).unwrap().to_rgb8(), r);
    assert_eq!(std::fs::read(p).unwrap(), bytes)
}
#[test]
fn exclusive() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("existing.png");
    std::fs::write(&out, b"keep").unwrap();
    assert!(export(&RgbImage::new(1, 1), &out).is_err());
    assert_eq!(std::fs::read(out).unwrap(), b"keep");
    assert!(export(&RgbImage::new(1, 1), &d.path().join("wrong.jpg")).is_err())
}
#[test]
fn limits() {
    assert!(matrix("invalid", 50).is_err());
    assert!(matrix("protan", 101).is_err());
    assert!(simulate(&RgbImage::new(12001, 1), "deutan", 100, &|| false).is_err())
}
#[test]
fn animation() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("animated.gif");
    let mut e = image::codecs::gif::GifEncoder::new(std::fs::File::create(&out).unwrap());
    for c in [0, 255] {
        e.encode_frame(image::Frame::new(RgbaImage::from_pixel(
            2,
            2,
            Rgba([c, 0, 0, 255]),
        )))
        .unwrap()
    }
    drop(e);
    assert!(load(&out).is_err())
}
#[test]
fn orientation() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("orient.jpg");
    let mut bytes = vec![];
    let mut enc = image::codecs::jpeg::JpegEncoder::new(&mut bytes);
    enc.set_exif_metadata(vec![
        0x49, 0x49, 42, 0, 8, 0, 0, 0, 1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, 6, 0, 0, 0, 0, 0, 0, 0,
    ])
    .unwrap();
    enc.encode_image(&RgbImage::new(20, 40)).unwrap();
    std::fs::write(&out, bytes).unwrap();
    assert_eq!(load(&out).unwrap().dimensions(), (40, 20))
}
#[test]
fn cancel() {
    use std::sync::atomic::{AtomicUsize, Ordering};
    let n = AtomicUsize::new(0);
    assert!(simulate(&RgbImage::new(200, 200), "protan", 100, &|| n
        .fetch_add(1, Ordering::Relaxed)
        > 2)
    .is_err());
    assert!(simulate(&RgbImage::new(1, 1), "protan", 0, &|| true).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("examples/palette.png");
    let out = d.path().join("converted.png");
    let bytes = std::fs::read(&p).unwrap();
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_colorvisionpreview"))
        .arg(&p)
        .args([
            "--mode",
            "tritan",
            "--amount",
            "65",
            "--backend",
            "scalar",
            "--output",
        ])
        .arg(&out)
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r);
    assert_eq!(image::open(out).unwrap().to_rgb8().dimensions(), (960, 520));
    assert_eq!(bytes, std::fs::read(p).unwrap())
}

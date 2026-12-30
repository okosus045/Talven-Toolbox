use image::{Rgba, RgbaImage};
use printproof::*;
use std::fs;
fn opts(mode: &str) -> Options {
    Options {
        mode: mode.into(),
        ..Options::default()
    }
}
fn approx(a: f64, b: f64) {
    assert!((a - b).abs() < 1e-6, "{a} != {b}");
}
#[test]
fn fit() {
    let l = compute(2400, 1600, &opts("fit")).unwrap();
    approx(l.image.w, 200.);
    approx(l.image.h, 200. * 1600. / 2400.);
    approx(l.retained_percent, 100.);
}
#[test]
fn fill() {
    let l = compute(2400, 1600, &opts("fill")).unwrap();
    approx(l.visible.w, 200.);
    approx(l.visible.h, 287.);
    assert!(l.retained_percent < 100.);
    assert!(l.source_box[0] > 0.);
}
#[test]
fn actual() {
    let l = compute(
        1200,
        600,
        &Options {
            mode: "actual".into(),
            source_dpi: 300.,
            ..Options::default()
        },
    )
    .unwrap();
    approx(l.image.w, 101.6);
    approx(l.image.h, 50.8);
    approx(l.effective_dpi, 300.);
}
#[test]
fn orientation() {
    let l = compute(
        100,
        200,
        &Options {
            orientation: "landscape".into(),
            ..Options::default()
        },
    )
    .unwrap();
    approx(l.paper.w, 297.);
    approx(l.paper.h, 210.);
}
#[test]
fn asymmetric() {
    let l = compute(
        100,
        200,
        &Options {
            margins: [10., 5., 20., 7.],
            ..Options::default()
        },
    )
    .unwrap();
    approx(l.printable.x, 7.);
    approx(l.printable.y, 10.);
    approx(l.printable.w, 198.);
    approx(l.printable.h, 267.);
}
#[test]
fn invalid_margins() {
    assert!(compute(
        1,
        1,
        &Options {
            margins: [150., 0., 150., 0.],
            ..Options::default()
        }
    )
    .is_err());
    assert!(compute(
        1,
        1,
        &Options {
            margins: [f64::NAN, 0., 0., 0.],
            ..Options::default()
        }
    )
    .is_err());
}
#[test]
fn invalid_dpi() {
    assert!(compute(
        1,
        1,
        &Options {
            source_dpi: 0.,
            ..Options::default()
        }
    )
    .is_err());
}
#[test]
fn invalid_dimensions() {
    assert!(compute(0, 1, &opts("fit")).is_err());
    assert!(compute(1_000_001, 1, &opts("fit")).is_err());
}
#[test]
fn borderless() {
    let l = compute(
        10,
        10,
        &Options {
            margins: [0.; 4],
            ..Options::default()
        },
    )
    .unwrap();
    assert!(l.warnings.iter().any(|w| w.contains("Zero margin")));
}
#[test]
fn source_box_exact() {
    let l = compute(2400, 1600, &opts("fit")).unwrap();
    approx(l.source_box[0], 0.);
    approx(l.source_box[1], 0.);
    approx(l.source_box[2], 2400.);
    approx(l.source_box[3], 1600.);
}
fn fixture() -> (tempfile::TempDir, std::path::PathBuf) {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("input.png");
    RgbaImage::from_pixel(100, 80, Rgba([255, 0, 0, 128]))
        .save(&p)
        .unwrap();
    (d, p)
}
#[test]
fn opens() {
    let (_d, p) = fixture();
    assert_eq!(open_image(&p).unwrap().dimensions(), (100, 80));
}
#[test]
fn preview_dimensions() {
    let (_d, p) = fixture();
    let im = open_image(&p).unwrap();
    let l = compute(im.width(), im.height(), &opts("fit")).unwrap();
    let out = render_page(&im, &l, 96, true).unwrap();
    assert_eq!(
        out.dimensions(),
        (
            (210f64 / 25.4 * 96.).round() as u32,
            (297f64 / 25.4 * 96.).round() as u32
        )
    );
}
#[test]
fn fill_center() {
    let mut im = RgbaImage::new(300, 100);
    for (x, _, p) in im.enumerate_pixels_mut() {
        *p = if (100..200).contains(&x) {
            Rgba([0, 255, 0, 255])
        } else {
            Rgba([255, 0, 0, 255])
        };
    }
    let l = compute(300, 100, &opts("fill")).unwrap();
    let page = render_page(&im, &l, 72, false).unwrap();
    assert_eq!(
        page.get_pixel(page.width() / 2, page.height() / 2).0,
        [0, 255, 0]
    );
}
#[test]
fn alpha() {
    let im = RgbaImage::from_pixel(10, 10, Rgba([255, 0, 0, 128]));
    let l = compute(10, 10, &opts("fit")).unwrap();
    let p = render_page(&im, &l, 72, false).unwrap();
    assert_eq!(
        p.get_pixel(p.width() / 2, p.height() / 2).0,
        [255, 127, 127]
    );
}
#[test]
fn export_unchanged() {
    let (d, p) = fixture();
    let before = fs::read(&p).unwrap();
    let im = open_image(&p).unwrap();
    let l = compute(100, 80, &opts("fit")).unwrap();
    let out = d.path().join("preview.png");
    export_png(&im, &l, &out, 96, true).unwrap();
    assert!(export_png(&im, &l, &out, 96, true).is_err());
    assert_eq!(fs::read(p).unwrap(), before);
}
#[test]
fn existing_foreign() {
    let (d, p) = fixture();
    let im = open_image(&p).unwrap();
    let l = compute(100, 80, &opts("fit")).unwrap();
    let out = d.path().join("existing.png");
    fs::write(&out, b"FOREIGN").unwrap();
    assert!(export_png(&im, &l, &out, 96, true).is_err());
    assert_eq!(fs::read(out).unwrap(), b"FOREIGN");
}
fn exif_orientation() -> Vec<u8> {
    vec![
        0x49, 0x49, 42, 0, 8, 0, 0, 0, 1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, 6, 0, 0, 0, 0, 0, 0, 0,
    ]
}
#[test]
fn orientation_exif() {
    use image::ImageEncoder;
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("rot.jpg");
    let mut out = vec![];
    let mut enc = image::codecs::jpeg::JpegEncoder::new(&mut out);
    enc.set_exif_metadata(exif_orientation()).unwrap();
    enc.encode_image(&image::RgbImage::new(40, 20)).unwrap();
    fs::write(&p, out).unwrap();
    assert_eq!(open_image(&p).unwrap().dimensions(), (20, 40));
}
#[test]
fn animated_rejected() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("anim.gif");
    let mut enc = image::codecs::gif::GifEncoder::new(fs::File::create(&p).unwrap());
    enc.encode_frames(vec![
        image::Frame::new(RgbaImage::new(2, 2)),
        image::Frame::new(RgbaImage::new(2, 2)),
    ])
    .unwrap();
    drop(enc);
    assert!(open_image(&p).is_err());
}
#[test]
fn bad_image() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("bad");
    fs::write(&p, b"bad").unwrap();
    assert!(open_image(&p).is_err());
}
#[test]
fn cli_geometry() {
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_printproof"))
        .args([
            "layout",
            "1200",
            "800",
            "--paper",
            "Letter",
            "--mode",
            "fill",
            "--margins",
            "10",
            "5",
            "10",
            "5",
            "--json",
        ])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["pixels"], serde_json::json!([1200, 800]));
}
#[test]
fn cli_preview() {
    let (d, p) = fixture();
    let out = d.path().join("preview.png");
    let s = std::process::Command::new(env!("CARGO_BIN_EXE_printproof"))
        .args([
            "preview",
            p.to_str().unwrap(),
            "--output",
            out.to_str().unwrap(),
            "--json",
        ])
        .output()
        .unwrap();
    assert!(s.status.success(), "{}", String::from_utf8_lossy(&s.stderr));
    assert!(out.exists());
}

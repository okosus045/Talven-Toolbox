use std::{path::Path, process::Command};
use videocropplanner::*;
fn demo() -> &'static Path {
    Path::new(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/examples/synthetic-landscape.png"
    ))
}
#[test]
fn portrait_landscape() {
    assert_eq!(
        plan(1920, 1080, 1080, 1920, "crop", 0.5, 0.5).unwrap().crop,
        [656, 0, 1264, 1080]
    );
    assert_eq!(
        plan(1080, 1920, 1920, 1080, "crop", 0.5, 0.5).unwrap().crop,
        [0, 656, 1080, 1264]
    );
}
#[test]
fn exact_and_edges() {
    assert!(
        plan(1920, 1080, 1080, 1080, "crop", 0.5, 0.5)
            .unwrap()
            .exact_aspect
    );
    assert_eq!(
        plan(200, 100, 100, 100, "crop", 0., 0.5).unwrap().crop,
        [0, 0, 100, 100]
    );
    assert_eq!(
        plan(200, 100, 100, 100, "crop", 1., 0.5).unwrap().crop,
        [100, 0, 200, 100]
    );
}
#[test]
fn letterbox() {
    let p = plan(1920, 1080, 1080, 1920, "letterbox", 0.5, 0.5).unwrap();
    assert_eq!(p.crop, [0, 0, 1920, 1080]);
    assert_eq!(p.placement, [0, 656, 1080, 1264]);
    assert!(!p.exact_aspect);
    assert_eq!(
        plan(4, 3, 7, 9, "letterbox", 0.5, 0.5).unwrap().placement,
        [0, 2, 7, 7]
    );
}
#[test]
fn invalid() {
    for (w, h) in [(0, 1), (20000, 1), (4000, 8000)] {
        assert!(plan(w, h, 1, 1, "crop", 0.5, 0.5).is_err());
    }
    assert!(plan(100, 100, 100, 100, "crop", f64::NAN, 0.5).is_err());
    assert!(plan(100, 100, 100, 100, "bogus", 0.5, 0.5).is_err());
}
#[test]
fn random_rectangles() {
    let mut state = 23u64;
    let mut next = || {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
        (state >> 32) as u32
    };
    for _ in 0..500 {
        let (w, h, ow, oh) = (
            next() % 3000 + 1,
            next() % 3000 + 1,
            next() % 3000 + 1,
            next() % 3000 + 1,
        );
        for mode in ["crop", "letterbox"] {
            let p = plan(
                w,
                h,
                ow,
                oh,
                mode,
                next() as f64 / u32::MAX as f64,
                next() as f64 / u32::MAX as f64,
            )
            .unwrap();
            let [l, t, a, b] = p.crop;
            let [x, y, c, d] = p.placement;
            assert!(l < a && a <= w && t < b && b <= h && x < c && c <= ow && y < d && d <= oh);
            assert!(if mode == "crop" {
                a - l == w || b - t == h
            } else {
                c - x == ow || d - y == oh
            });
        }
    }
}
#[test]
fn render_pixels() {
    let im = image::RgbImage::from_pixel(20, 10, image::Rgb([255, 0, 0]));
    let p = plan(20, 10, 20, 20, "letterbox", 0.5, 0.5).unwrap();
    let out = render(&im, &p).unwrap();
    assert_eq!(out.dimensions(), (20, 20));
    assert_eq!(out.get_pixel(0, 0).0, [0, 0, 0]);
    assert_eq!(out.get_pixel(10, 10).0, [255, 0, 0]);
}
#[test]
fn actual_cli() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("new.png");
    let before = std::fs::read(demo()).unwrap();
    let cmd = || {
        Command::new(env!("CARGO_BIN_EXE_videocropplanner"))
            .args([
                "plan",
                "--image",
                demo().to_str().unwrap(),
                "--output",
                "320",
                "480",
                "--preview",
                out.to_str().unwrap(),
            ])
            .output()
            .unwrap()
    };
    let r = cmd();
    assert!(r.status.success(), "{:?}", r.stderr);
    let v: serde_json::Value = serde_json::from_slice(&r.stdout).unwrap();
    assert_eq!(v["output"], serde_json::json!([320, 480]));
    assert_eq!(
        image::open(&out).unwrap().to_rgb8().dimensions(),
        (320, 480)
    );
    let b = std::fs::read(&out).unwrap();
    assert!(!cmd().status.success());
    assert_eq!(b, std::fs::read(&out).unwrap());
    assert_eq!(before, std::fs::read(demo()).unwrap());
}
#[test]
fn no_image_export_and_missing_output() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("new.png");
    assert!(!Command::new(env!("CARGO_BIN_EXE_videocropplanner"))
        .args([
            "plan",
            "--size",
            "1920",
            "1080",
            "--output",
            "1080",
            "1920",
            "--preview",
            out.to_str().unwrap()
        ])
        .output()
        .unwrap()
        .status
        .success());
    assert!(!out.exists());
    assert!(!Command::new(env!("CARGO_BIN_EXE_videocropplanner"))
        .args(["plan", "--size", "1920", "1080"])
        .output()
        .unwrap()
        .status
        .success());
}
#[test]
fn rejects_gif_disguised() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("fake.png");
    let mut e = image::codecs::gif::GifEncoder::new(std::fs::File::create(&p).unwrap());
    e.encode_frame(image::Frame::new(image::RgbaImage::new(8, 8)))
        .unwrap();
    drop(e);
    assert!(read_still(&p).is_err());
}

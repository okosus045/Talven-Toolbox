use image::{GrayImage, Luma, Rgb, RgbImage, Rgba, RgbaImage};
use screendiff::*;
fn white(w: u32, h: u32) -> RgbImage {
    RgbImage::from_pixel(w, h, Rgb([255; 3]))
}
#[test]
fn identical() {
    let a = white(12, 5);
    let d = compare(a.clone(), a, 0, "strict", 32, &|| false).unwrap();
    assert_eq!(d.report.changed_pixels, 0);
    assert_eq!(d.report.max_channel_delta, 0);
    assert_eq!(d.report.regions.len(), 0);
    assert_eq!(*d.heatmap.get_pixel(1, 1), Rgb([107; 3]))
}
#[test]
fn threshold() {
    let a = RgbImage::from_pixel(4, 1, Rgb([10; 3]));
    let mut b = a.clone();
    for (x, p) in [[11, 10, 10], [10, 20, 10], [10, 10, 30], [0, 10, 10]]
        .into_iter()
        .enumerate()
    {
        b.put_pixel(x as u32, 0, Rgb(p))
    }
    let d = compare(a, b, 10, "strict", 32, &|| false).unwrap();
    let r = d.report;
    assert_eq!(r.changed_pixels, 1);
    assert_eq!(r.max_channel_delta, 20);
    assert_eq!(r.mean_max_channel_delta, 10.25);
    assert_eq!(r.regions[0].bounds, [2, 0, 3, 1]);
    assert_eq!(r.regions[0].changed_pixels, 1)
}
#[test]
fn threshold_255() {
    let d = compare(
        white(10, 10),
        RgbImage::new(10, 10),
        255,
        "strict",
        32,
        &|| false,
    )
    .unwrap();
    assert_eq!(d.report.changed_pixels, 0);
    assert_eq!(d.report.max_channel_delta, 255)
}
#[test]
fn grouping() {
    let mut m = GrayImage::new(80, 80);
    for (x, y) in [
        (7, 7),
        (8, 8),
        (72, 72),
        (73, 72),
        (74, 72),
        (72, 73),
        (73, 73),
        (74, 73),
    ] {
        m.put_pixel(x, y, Luma([255]));
    }
    let r = grouped_regions(&m, 8, &|| false).unwrap();
    assert_eq!(r.len(), 2);
    assert_eq!(r[0].bounds, [72, 72, 75, 74]);
    assert_eq!(r[0].changed_pixels, 6);
    assert_eq!(r[1].bounds, [7, 7, 9, 9]);
    assert_eq!(r[1].occupied_tiles, 2)
}
#[test]
fn count_matches_mask() {
    for t in [8, 16, 32, 128] {
        let a = RgbImage::new(123, 87);
        let mut b = a.clone();
        for i in 0..150 {
            b.put_pixel((i * 37) % 123, (i * 17) % 87, Rgb([250, 20, 120]));
        }
        let d = compare(a, b, 0, "strict", t, &|| false).unwrap();
        assert_eq!(
            d.report.changed_pixels,
            d.mask.pixels().filter(|p| p[0] == 255).count() as u64
        );
        assert_eq!(
            d.report.changed_pixels,
            d.report
                .regions
                .iter()
                .map(|r| r.changed_pixels)
                .sum::<u64>()
        )
    }
}
#[test]
fn resize_explicit() {
    assert!(compare(white(80, 65), white(40, 40), 0, "strict", 32, &|| false).is_err());
    let d = compare(
        white(80, 65),
        white(40, 40),
        0,
        "resize-second",
        32,
        &|| false,
    )
    .unwrap();
    assert!(d.report.approximate);
    assert_eq!(d.report.original_second_size, (40, 40));
    assert_eq!(d.report.changed_pixels, 0);
    let r = compare(white(2, 2), white(2, 2), 0, "resize-second", 32, &|| false).unwrap();
    assert!(!r.report.approximate)
}
#[test]
fn alpha() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.png");
    let b = d.path().join("b.png");
    RgbaImage::from_pixel(8, 8, Rgba([255, 0, 0, 0]))
        .save(&a)
        .unwrap();
    RgbaImage::from_pixel(8, 8, Rgba([0, 255, 255, 0]))
        .save(&b)
        .unwrap();
    let r = compare(
        load(&a).unwrap(),
        load(&b).unwrap(),
        0,
        "strict",
        32,
        &|| false,
    )
    .unwrap();
    assert_eq!(r.report.changed_pixels, 0);
    assert_eq!(*r.first.get_pixel(0, 0), Rgb([255; 3]))
}
#[test]
fn export_private_no_overwrite() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("private-name.json");
    let heat = d.path().join("private-name.png");
    let r = compare(white(3, 3), RgbImage::new(3, 3), 0, "strict", 8, &|| false).unwrap();
    export_report(&r, &out).unwrap();
    export_heatmap(&r, &heat).unwrap();
    let bytes = std::fs::read(&out).unwrap();
    assert!(!String::from_utf8_lossy(&bytes).contains("private-name"));
    assert!(export_report(&r, &out).is_err());
    assert_eq!(bytes, std::fs::read(out).unwrap());
    assert!(export_heatmap(&r, &heat).is_err());
    assert_eq!(image::open(heat).unwrap().to_rgb8(), r.heatmap)
}
#[test]
fn cancel_and_args() {
    assert!(compare(white(10, 20), white(10, 20), 0, "strict", 1, &|| false).is_err());
    assert!(compare(white(10, 20), white(10, 20), 0, "strict", 8, &|| true).is_err());
    assert!(grouped_regions(&GrayImage::new(20, 20), 8, &|| true).is_err())
}
#[test]
fn fixture() {
    let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("examples");
    let r = compare(
        load(&folder.join("before.png")).unwrap(),
        load(&folder.join("after.png")).unwrap(),
        0,
        "strict",
        32,
        &|| false,
    )
    .unwrap();
    assert_eq!(r.report.changed_pixels, 4741);
    assert_eq!(r.report.region_count, 2);
    assert_eq!(r.report.total_pixels, 547200)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("examples");
    let out = d.path().join("report.json");
    let heat = d.path().join("heat.png");
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_screendiff"))
        .arg(p.join("before.png"))
        .arg(p.join("after.png"))
        .arg("--report")
        .arg(&out)
        .arg("--heatmap")
        .arg(&heat)
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r);
    let j: serde_json::Value = serde_json::from_slice(&std::fs::read(out).unwrap()).unwrap();
    assert_eq!(j["changed_pixels"], 4741);
    assert_eq!(j["region_count"], 2);
    assert_eq!(image::open(heat).unwrap().width(), 960)
}

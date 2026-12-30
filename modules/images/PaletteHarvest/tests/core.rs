use image::ImageEncoder;
use image::{DynamicImage, Rgba, RgbaImage};
use paletteharvest::*;
fn p() -> Palette {
    quantize(
        [[255, 0, 0, 255], [0, 0, 255, 128], [0, 255, 0, 0]],
        8,
        1,
        (3, 1),
        (3, 1),
    )
    .unwrap()
}
#[test]
fn alpha() {
    let p = p();
    assert_eq!(p.included_samples, 2);
    assert_eq!(p.excluded_samples, 1);
    assert_eq!(p.total_alpha_weight, 383);
    assert_eq!(p.colors[0].hex, "#FF0000");
    assert!((p.colors.iter().map(|c| c.percentage).sum::<f64>() - 100.).abs() < 1e-10)
}
#[test]
fn threshold() {
    let p = quantize([[255, 0, 0, 255], [0, 0, 255, 128]], 8, 129, (2, 1), (2, 1)).unwrap();
    assert_eq!(p.colors.len(), 1)
}
#[test]
fn empty() {
    assert!(quantize([[1, 2, 3, 0]], 8, 1, (1, 1), (1, 1)).is_err())
}
#[test]
fn validation() {
    assert!(quantize([[1, 2, 3, 255]], 25, 1, (1, 1), (1, 1)).is_err());
    assert!(quantize([[1, 2, 3, 255]], 8, 0, (1, 1), (1, 1)).is_err());
    assert!(quantize(
        std::iter::repeat_n([1, 2, 3, 255], 65537),
        8,
        1,
        (1, 1),
        (1, 1)
    )
    .is_err())
}
#[test]
fn centroid() {
    let p = quantize([[255, 0, 0, 255], [0, 0, 255, 255]], 1, 1, (2, 1), (2, 1)).unwrap();
    assert_eq!(p.colors[0].hex, "#800080")
}
#[test]
fn deterministic() {
    let a = [
        [3, 5, 7, 128],
        [255, 50, 5, 255],
        [1, 1, 1, 255],
        [0, 0, 0, 255],
    ];
    let x = quantize(a, 2, 1, (4, 1), (4, 1)).unwrap();
    let y = quantize(a.into_iter().rev(), 2, 1, (4, 1), (4, 1)).unwrap();
    assert_eq!(
        serde_json::to_string(&x).unwrap(),
        serde_json::to_string(&y).unwrap()
    )
}
#[test]
fn edit() {
    let mut p = p();
    let old = p.colors[0].weight;
    p.edit(0, "#abcdef").unwrap();
    assert_eq!(p.colors[0].hex, "#ABCDEF");
    assert_eq!(p.colors[0].original_hex, "#FF0000");
    assert!(p.colors[0].edited);
    assert_eq!(old, p.colors[0].weight);
    assert!(p.edit(0, "#no").is_err())
}
#[test]
fn svg_structure() {
    let s = String::from_utf8(svg(&p())).unwrap();
    assert!(s.contains("#FF0000"));
    assert!(s.ends_with("</svg>\n"))
}
#[test]
fn ase_structure() {
    let b = ase(&p());
    assert_eq!(&b[..4], b"ASEF");
    assert_eq!(u32::from_be_bytes(b[8..12].try_into().unwrap()), 2);
    assert_eq!(&b[12..14], &[0, 1]);
    let len = u32::from_be_bytes(b[14..18].try_into().unwrap()) as usize;
    assert_eq!(len, 36);
    assert_eq!(&b[36..40], b"RGB ")
}
#[test]
fn sampled_grid() {
    for (w, h) in [(30000, 1), (1, 30000), (30000, 30000), (10, 10)] {
        let (a, b) = dims(w, h);
        assert!(a * b <= 65536);
        assert!(a > 0 && b > 0)
    }
    let im = DynamicImage::ImageRgba8(RgbaImage::from_pixel(400, 200, Rgba([10, 20, 30, 255])));
    let p = harvest(&im, 8, 1).unwrap();
    assert_eq!(p.colors[0].hex, "#0A141E")
}
#[test]
fn no_overwrite() {
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("out.json");
    save(&p(), &out).unwrap();
    let before = std::fs::read(&out).unwrap();
    assert!(save(&p(), &out).is_err());
    assert_eq!(before, std::fs::read(out).unwrap())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let path = d.path().join("private-name.png");
    RgbaImage::from_pixel(2, 2, Rgba([1, 2, 3, 255]))
        .save(&path)
        .unwrap();
    let bytes = std::fs::read(&path).unwrap();
    let out = d.path().join("pal.ase");
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_paletteharvest"))
        .arg(&path)
        .args(["--json", "--output"])
        .arg(&out)
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r);
    let s = String::from_utf8(r.stdout).unwrap();
    assert!(s.contains("#010203"));
    assert!(!s.contains("private-name"));
    assert_eq!(bytes, std::fs::read(path).unwrap());
    assert_eq!(&std::fs::read(out).unwrap()[..4], b"ASEF")
}
#[test]
fn orientation() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("rotate.jpg");
    let mut bytes = vec![];
    let mut enc = image::codecs::jpeg::JpegEncoder::new(&mut bytes);
    enc.set_exif_metadata(vec![
        0x49, 0x49, 42, 0, 8, 0, 0, 0, 1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, 6, 0, 0, 0, 0, 0, 0, 0,
    ])
    .unwrap();
    enc.encode_image(&image::RgbImage::new(20, 40)).unwrap();
    std::fs::write(&p, &bytes).unwrap();
    let pal = harvest(&load(&p).unwrap(), 8, 1).unwrap();
    assert_eq!(pal.image_pixels, (40, 20));
    assert_eq!(std::fs::read(p).unwrap(), bytes)
}
#[test]
fn exact_block_colors() {
    let im = DynamicImage::ImageRgba8(RgbaImage::from_fn(100, 100, |x, _| {
        if x < 50 {
            Rgba([255, 0, 0, 255])
        } else {
            Rgba([0, 0, 255, 255])
        }
    }));
    let p = harvest(&im, 2, 1).unwrap();
    assert_eq!(p.colors.len(), 2);
    assert_eq!(p.colors[0].hex, "#0000FF");
    assert_eq!(p.colors[1].hex, "#FF0000");
    assert_eq!(p.colors[0].percentage, 50.)
}

use imagechannelstats::*;
#[test]
fn counts() {
    let im = image::RgbaImage::from_raw(3, 1, vec![255, 0, 0, 0, 0, 255, 0, 128, 0, 0, 255, 255])
        .unwrap();
    let r = stats(&im);
    assert_eq!((r.transparent, r.translucent, r.opaque), (1, 1, 1));
    assert_eq!(r.histogram_rgba[0][255], 1);
    assert_eq!(r.mean_rgba[1], 85.);
}
#[test]
fn invalid() {
    let p = tempfile::NamedTempFile::new().unwrap();
    std::fs::write(p.path(), "not PNG").unwrap();
    assert!(load(p.path()).is_err());
}
#[test]
fn actual_cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("image.png");
    image::RgbaImage::from_pixel(4, 3, image::Rgba([1, 2, 3, 128]))
        .save(&p)
        .unwrap();
    let before = std::fs::read(&p).unwrap();
    let o = std::process::Command::new(env!("CARGO_BIN_EXE_imagechannelstats"))
        .arg(&p)
        .output()
        .unwrap();
    assert!(o.status.success());
    let r: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r["translucent"], 12);
    assert_eq!(r["histogram_rgba"][0][1], 12);
    assert_eq!(before, std::fs::read(&p).unwrap());
}

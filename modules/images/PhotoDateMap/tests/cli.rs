use photodatemap::*;
use std::{path::Path, process::Command, sync::atomic::AtomicBool};
fn demo() -> &'static Path {
    Path::new(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/examples/synthetic_photos"
    ))
}
#[test]
fn captures() {
    assert_eq!(
        capture("2024:05:01 10:11:12", Some("+03:30")),
        Some(("2024-05".into(), true))
    );
    for s in ["bad", "+14:01", "+02:99"] {
        assert_eq!(capture("2024:05:01 10:11:12", Some(s)).unwrap().1, false)
    }
    for s in ["2024:02:30 10:11:12", "2024-01-01", "0000:00:00 00:00:00"] {
        assert!(capture(s, None).is_none())
    }
}
#[test]
fn synthetic_demo() {
    let r = scan(demo(), false, false, 2000, &AtomicBool::new(false))
        .unwrap()
        .report();
    assert_eq!(r.photo_count, 4);
    for (m, s, k) in [
        ("2024-05", "exif_capture", "known"),
        ("2024-05", "exif_capture", "unknown"),
        ("2025-01", "exif_capture", "known"),
        ("unknown", "unknown", "unknown"),
    ] {
        assert!(r
            .months
            .iter()
            .any(|x| x.month == m && x.date_source == s && x.timezone == k && x.count == 1));
    }
}
#[test]
fn bounds_cancel() {
    let c = AtomicBool::new(true);
    assert!(scan(demo(), false, false, 2000, &c).unwrap().cancelled);
    c.store(false, std::sync::atomic::Ordering::Relaxed);
    let s = scan(demo(), false, false, 1, &c).unwrap();
    assert_eq!(s.items.len(), 1);
    assert!(s.truncated);
    assert!(scan(demo(), false, false, 0, &c).is_err());
}
#[test]
fn preview_thumbnail() {
    let i = read_item(&demo().join("synthetic-1.jpg"), false).unwrap();
    let p = thumbnail(&i).unwrap();
    assert!(p.width() <= 300 && p.height() <= 220);
}
#[test]
fn recursive_fallback_invalid() {
    let d = tempfile::tempdir().unwrap();
    let sub = d.path().join("sub");
    std::fs::create_dir(&sub).unwrap();
    image::RgbImage::new(8, 8)
        .save(sub.join("image.png"))
        .unwrap();
    std::fs::write(d.path().join("bad.jpg"), "invalid").unwrap();
    let c = AtomicBool::new(false);
    let a = scan(d.path(), false, false, 2000, &c).unwrap();
    assert!(a.items.is_empty());
    assert_eq!(a.skipped, 1);
    let b = scan(d.path(), true, true, 2000, &c).unwrap();
    assert_eq!(b.items.len(), 1);
    assert_eq!(b.items[0].source, "filesystem_modified");
    assert!(b.items[0].known);
}
#[cfg(unix)]
#[test]
fn links() {
    let d = tempfile::tempdir().unwrap();
    std::os::unix::fs::symlink(demo().join("synthetic-1.jpg"), d.path().join("link.jpg")).unwrap();
    assert!(scan(d.path(), true, false, 2000, &AtomicBool::new(false))
        .unwrap()
        .items
        .is_empty());
}
#[test]
fn cli_privacy_export() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("report.json");
    let output = Command::new(env!("CARGO_BIN_EXE_photodatemap"))
        .args([
            "scan",
            demo().to_str().unwrap(),
            "--report",
            p.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(output.status.success());
    let s = String::from_utf8(output.stdout).unwrap();
    assert!(!s.contains("synthetic-"));
    assert!(!s.contains("10:11:12"));
    assert!(!s.contains("+03:00"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["photo_count"], 4);
    assert_eq!(std::fs::read_to_string(&p).unwrap(), s);
    assert!(!Command::new(env!("CARGO_BIN_EXE_photodatemap"))
        .args([
            "scan",
            demo().to_str().unwrap(),
            "--report",
            p.to_str().unwrap()
        ])
        .output()
        .unwrap()
        .status
        .success());
}
#[test]
fn nested_exif_and_orientation() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("nested.jpg");
    let mut exif = Vec::new();
    exif.extend(b"II");
    exif.extend(42u16.to_le_bytes());
    exif.extend(8u32.to_le_bytes());
    exif.extend(1u16.to_le_bytes());
    exif.extend(34665u16.to_le_bytes());
    exif.extend(4u16.to_le_bytes());
    exif.extend(1u32.to_le_bytes());
    exif.extend(26u32.to_le_bytes());
    exif.extend(0u32.to_le_bytes());
    exif.extend(2u16.to_le_bytes());
    exif.extend(36867u16.to_le_bytes());
    exif.extend(2u16.to_le_bytes());
    exif.extend(20u32.to_le_bytes());
    exif.extend(56u32.to_le_bytes());
    exif.extend(36881u16.to_le_bytes());
    exif.extend(2u16.to_le_bytes());
    exif.extend(7u32.to_le_bytes());
    exif.extend(76u32.to_le_bytes());
    exif.extend(0u32.to_le_bytes());
    exif.extend(b"2023:08:03 03:00:00\0-04:00\0");
    let mut enc = image::codecs::jpeg::JpegEncoder::new(std::fs::File::create(&p).unwrap());
    use image::ImageEncoder;
    enc.set_exif_metadata(exif).unwrap();
    enc.encode_image(&image::RgbImage::new(20, 20)).unwrap();
    let i = read_item(&p, false).unwrap();
    assert_eq!(i.month, "2023-08");
    assert!(i.known);
}
#[cfg(unix)]
#[test]
fn stale_preview_link_is_rejected() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("x.jpg");
    std::fs::copy(demo().join("synthetic-1.jpg"), &p).unwrap();
    let i = read_item(&p, false).unwrap();
    std::fs::remove_file(&p).unwrap();
    std::os::unix::fs::symlink(demo().join("synthetic-1.jpg"), &p).unwrap();
    assert!(thumbnail_scoped(d.path(), &i).is_err());
}

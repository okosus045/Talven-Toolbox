use image::ImageEncoder;
use metascrub::*;
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
fn chunk(t: &[u8; 4], d: &[u8]) -> Vec<u8> {
    let mut b = vec![];
    b.extend((d.len() as u32).to_be_bytes());
    b.extend(t);
    b.extend(d);
    b.extend(crc32fast::hash(&b[4..]).to_be_bytes());
    b
}
fn png() -> Vec<u8> {
    let mut b = vec![];
    image::codecs::png::PngEncoder::new(&mut b)
        .write_image(
            &[255, 0, 0, 128, 0, 255, 0, 255],
            2,
            1,
            image::ExtendedColorType::Rgba8,
        )
        .unwrap();
    b
}
fn decorated() -> Vec<u8> {
    let mut b = png();
    let mut x = chunk(b"tEXt", b"Author\0synthetic-private-name");
    x.extend(chunk(
        b"tEXt",
        b"arbitrary-private-label\0synthetic-private-value",
    ));
    let exif = [
        b'I', b'I', 42, 0, 8, 0, 0, 0, 1, 0, 0x25, 0x88, 4, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ];
    x.extend(chunk(b"eXIf", &exif));
    b.splice(33..33, x);
    b
}
#[test]
fn privacy_and_pixels() {
    let (_t, p) = temp();
    let f = p.join("source.png");
    fs::write(&f, decorated()).unwrap();
    let c = AtomicBool::new(false);
    let a = audit(&f, &c).unwrap();
    assert_eq!(a.report.gps_present, Some(true));
    assert!(a.report.known_text_keys.contains("Author"));
    assert_eq!(a.report.other_text_key_count, 1);
    let j = serde_json::to_string(&a.report).unwrap();
    assert!(
        !j.contains("synthetic-private")
            && !j.contains("arbitrary-private-label")
            && !j.contains("source.png")
    );
    let out = p.join("clean.png");
    let e = export(&a, &out, true, &c).unwrap();
    assert!(e.only_ihdr_idat_iend && e.decoded_pixels_match);
    let clean = audit(&out, &c).unwrap();
    assert_eq!(
        clean.report.decoded_rgba_sha256,
        a.report.decoded_rgba_sha256
    );
    assert_eq!(clean.report.other_text_key_count, 0);
    assert!(!clean.report.known_info_keys.contains("exif"));
    assert_eq!(fs::read(&f).unwrap(), decorated());
}
#[test]
fn cli_confirmation_and_new_only() {
    let (_t, p) = temp();
    let f = p.join("photo.png");
    let o = p.join("other.png");
    fs::write(&f, png()).unwrap();
    let cmd = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_metascrub"));
        cmd.arg(&f).arg("--output-png").arg(&o);
        cmd
    };
    assert_eq!(cmd().output().unwrap().status.code(), Some(2));
    assert!(!o.exists());
    assert!(cmd()
        .arg("--confirm-conversion")
        .output()
        .unwrap()
        .status
        .success());
    let b = fs::read(&o).unwrap();
    assert_eq!(
        cmd()
            .arg("--confirm-conversion")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
    assert_eq!(fs::read(&o).unwrap(), b);
}
#[test]
fn invalid_png() {
    let (_t, p) = temp();
    let f = p.join("a.png");
    let c = AtomicBool::new(false);
    for b in [
        vec![1, 2],
        {
            let mut b = png();
            b.push(1);
            b
        },
        {
            let mut b = png();
            b[20] ^= 1;
            b
        },
        {
            let mut b = png();
            b.splice(33..33, chunk(b"acTL", &[0; 8]));
            b
        },
    ] {
        fs::write(&f, b).unwrap();
        assert!(audit(&f, &c).is_err());
    }
}
#[test]
fn cancellation() {
    let (_t, p) = temp();
    let f = p.join("a.png");
    fs::write(&f, png()).unwrap();
    let c = AtomicBool::new(true);
    assert!(audit(&f, &c).is_err());
    let a = audit(&f, &AtomicBool::new(false)).unwrap();
    let o = p.join("b.png");
    assert!(export(&a, &o, true, &c).is_err());
    assert!(!o.exists());
}
#[test]
fn jpeg_webp() {
    let (_t, p) = temp();
    let c = AtomicBool::new(false);
    let mut b = vec![];
    image::codecs::jpeg::JpegEncoder::new(&mut b)
        .write_image(
            &[20, 30, 40, 50, 60, 70],
            2,
            1,
            image::ExtendedColorType::Rgb8,
        )
        .unwrap();
    let f = p.join("a.jpg");
    fs::write(&f, b).unwrap();
    let a = audit(&f, &c).unwrap();
    assert_eq!(a.report.format, "JPEG");
    let mut b = vec![];
    image::codecs::webp::WebPEncoder::new_lossless(&mut b)
        .write_image(
            &[20, 30, 40, 50, 60, 70],
            2,
            1,
            image::ExtendedColorType::Rgb8,
        )
        .unwrap();
    let f = p.join("b.webp");
    fs::write(&f, b).unwrap();
    assert_eq!(audit(&f, &c).unwrap().report.format, "WEBP");
}
#[cfg(unix)]
#[test]
fn symlink_refused() {
    let (_t, p) = temp();
    let f = p.join("a.png");
    fs::write(&f, png()).unwrap();
    std::os::unix::fs::symlink(&f, p.join("link.png")).unwrap();
    assert!(audit(&p.join("link.png"), &AtomicBool::new(false)).is_err());
}
#[test]
fn report_new_only() {
    let (_t, p) = temp();
    let f = p.join("a.png");
    fs::write(&f, png()).unwrap();
    let a = audit(&f, &AtomicBool::new(false)).unwrap();
    let o = p.join("report.json");
    report(&a.report, &o).unwrap();
    assert!(report(&a.report, &o).is_err());
}

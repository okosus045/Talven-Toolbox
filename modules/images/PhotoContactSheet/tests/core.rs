use image::{Rgb, RgbImage, Rgba, RgbaImage};
use photocontactsheet::*;
use std::sync::atomic::{AtomicUsize, Ordering};
fn layout() -> Layout {
    Layout {
        width: 140,
        height: 100,
        rows: 1,
        cols: 2,
        margin: 10,
        gap: 10,
        cover: false,
        labels: false,
    }
}
fn fixture() -> (tempfile::TempDir, Vec<std::path::PathBuf>) {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.png");
    let b = d.path().join("b.png");
    RgbImage::from_pixel(100, 50, Rgb([255, 0, 0]))
        .save(&a)
        .unwrap();
    RgbaImage::from_pixel(50, 100, Rgba([255, 0, 0, 0]))
        .save(&b)
        .unwrap();
    (d, vec![a, b])
}
#[test]
fn geometry() {
    let l = layout();
    assert_eq!(
        l.boxes().unwrap(),
        vec![[10, 10, 65, 90], [75, 10, 130, 90]]
    );
    assert_eq!(l.pages(5), 3)
}
#[test]
fn invalid_geometry() {
    let mut l = layout();
    l.gap = 150;
    assert!(l.validate().is_err());
    l.gap = 0;
    l.rows = 0;
    assert!(l.validate().is_err())
}
#[test]
fn fit_and_alpha() {
    let (_d, p) = fixture();
    let s = render(&p, &layout(), 1, None, &|| false).unwrap();
    assert_eq!(*s.image.get_pixel(30, 50), Rgb([255, 0, 0]));
    assert_eq!(*s.image.get_pixel(30, 12), Rgb([242, 244, 245]));
    assert_eq!(*s.image.get_pixel(100, 50), Rgb([255; 3]));
    assert!(s.issues.is_empty())
}
#[test]
fn cover() {
    let (_d, p) = fixture();
    let mut l = layout();
    l.cover = true;
    let s = render(&p, &l, 1, None, &|| false).unwrap();
    assert_eq!(*s.image.get_pixel(30, 12), Rgb([255, 0, 0]))
}
#[test]
fn pagination() {
    let (_d, p) = fixture();
    let s = render(&[p.clone(), p].concat(), &layout(), 2, None, &|| false).unwrap();
    assert_eq!(s.page_count, 2);
    assert_eq!(s.count, 2)
}
#[test]
fn missing_refusal() {
    let (d, mut p) = fixture();
    p[0] = d.path().join("bad");
    let s = render(&p, &layout(), 1, None, &|| false).unwrap();
    assert_eq!(s.issues[0].slot, 1);
    let dst = d.path().join("new.png");
    assert!(export(&s, &dst, false).is_err());
    assert!(!dst.exists());
    export(&s, &dst, true).unwrap();
}
#[test]
fn no_overwrite() {
    let (d, p) = fixture();
    let s = render(&p, &layout(), 1, None, &|| false).unwrap();
    let a = std::fs::read(&p[0]).unwrap();
    assert!(export(&s, &p[0], false).is_err());
    assert_eq!(a, std::fs::read(&p[0]).unwrap());
    let out = d.path().join("out.png");
    export(&s, &out, false).unwrap();
    let b = std::fs::read(out).unwrap();
    assert!(!b.windows(4).any(|x| x == b"pHYs" || x == b"eXIf"))
}
#[test]
fn cancel() {
    let (_d, p) = fixture();
    let n = AtomicUsize::new(0);
    assert!(render(&p, &layout(), 1, None, &|| n
        .fetch_add(1, Ordering::Relaxed)
        > 0)
    .is_err())
}
#[test]
fn folders() {
    let (d, p) = fixture();
    let sub = d.path().join("sub");
    std::fs::create_dir(&sub).unwrap();
    std::fs::copy(&p[0], sub.join("z.png")).unwrap();
    assert_eq!(collect_folder(d.path(), false).unwrap().0.len(), 2);
    assert_eq!(collect_folder(d.path(), true).unwrap().0.len(), 3);
    assert_eq!(
        ordered_unique(vec![p[0].clone(), p[0].clone()])
            .unwrap()
            .len(),
        1
    )
}
#[test]
fn invalid_page() {
    let (_d, p) = fixture();
    assert!(render(&p, &layout(), 0, None, &|| false).is_err());
    assert!(render(&p, &layout(), 2, None, &|| false).is_err())
}
#[test]
fn labels_private_default() {
    let (_d, p) = fixture();
    let s = render(&p, &layout(), 1, None, &|| false).unwrap();
    let mut l = layout();
    l.labels = true;
    if let Ok(t) = render(&p, &l, 1, None, &|| false) {
        assert_ne!(s.image, t.image)
    }
}
#[test]
fn cli() {
    let (d, p) = fixture();
    let out = d.path().join("sheet.png");
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_photocontactsheet"))
            .args([p[0].as_os_str(), p[1].as_os_str()])
            .args([
                "--width", "140", "--height", "100", "--rows", "1", "--cols", "2", "--margin",
                "10", "--gap", "10", "--output",
            ])
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert_eq!(image::open(out).unwrap().width(), 140)
}
#[test]
fn preview_ratio() {
    let (_d, p) = fixture();
    let l = Layout {
        width: 1000,
        height: 1500,
        rows: 2,
        cols: 2,
        margin: 40,
        gap: 12,
        cover: false,
        labels: false,
    };
    let s = render(&p, &l, 1, Some(600), &|| false).unwrap();
    assert_eq!(s.image.dimensions(), (400, 600));
}
#[cfg(unix)]
#[test]
fn symlink_skipped() {
    let (d, p) = fixture();
    let link = d.path().join("link.png");
    std::os::unix::fs::symlink(&p[0], &link).unwrap();
    assert_eq!(collect_folder(d.path(), false).unwrap().0.len(), 2);
    let s = render(&[link], &layout(), 1, None, &|| false).unwrap();
    assert_eq!(s.issues.len(), 1);
}
#[test]
fn no_private_placeholder_name() {
    let (d, _) = fixture();
    let a = render(&[d.path().join("secretA.png")], &layout(), 1, None, &|| {
        false
    })
    .unwrap();
    let b = render(&[d.path().join("secretB.png")], &layout(), 1, None, &|| {
        false
    })
    .unwrap();
    assert_eq!(a.image, b.image)
}

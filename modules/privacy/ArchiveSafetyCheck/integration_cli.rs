use archivesafetycheck::*;
use std::{fs, path::PathBuf, process::Command};
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
fn zip(names: &[(&str, u32, u16, u32)]) -> Vec<u8> {
    let mut b = vec![0u8; 32];
    let start = b.len();
    for (name, size, flags, attrs) in names {
        let mut h = vec![0; 46];
        h[..4].copy_from_slice(b"PK\x01\x02");
        h[8..10].copy_from_slice(&flags.to_le_bytes());
        h[24..28].copy_from_slice(&size.to_le_bytes());
        h[28..30].copy_from_slice(&(name.len() as u16).to_le_bytes());
        h[38..42].copy_from_slice(&attrs.to_le_bytes());
        b.extend(h);
        b.extend(name.as_bytes());
    }
    let n = (b.len() - start) as u32;
    b.extend(b"PK\x05\x06");
    b.extend([0; 4]);
    b.extend((names.len() as u16).to_le_bytes());
    b.extend((names.len() as u16).to_le_bytes());
    b.extend(n.to_le_bytes());
    b.extend((start as u32).to_le_bytes());
    b.extend([0; 2]);
    b
}
#[test]
fn warnings_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("a.zip");
    fs::write(
        &f,
        zip(&[
            ("../synthetic-secret.exe", 100, 1, 0),
            ("foo", 20_000_000, 0, 0xa0000000),
            ("FOO", 0, 0, 0),
            ("CON", 0, 0, 0),
        ]),
    )
    .unwrap();
    let r = inspect(&f, false).unwrap();
    assert_eq!(r.flagged, 4);
    let s = serde_json::to_string(&r).unwrap();
    assert!(!s.contains("synthetic-secret"));
    assert!(
        s.contains("absolute_or_traversal")
            && s.contains("duplicate_or_case_collision")
            && s.contains("high_declared_ratio")
            && s.contains("symlink_entry")
    );
}
#[test]
fn cli_status_and_invalid() {
    let (_t, p) = temp();
    let f = p.join("a.zip");
    fs::write(&f, zip(&[("a.txt", 0, 0, 0)])).unwrap();
    let run = || {
        Command::new(env!("CARGO_BIN_EXE_archivesafetycheck"))
            .arg(&f)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    fs::write(&f, zip(&[("a.exe", 0, 0, 0)])).unwrap();
    assert_eq!(run().status.code(), Some(1));
    fs::write(&f, b"broken").unwrap();
    assert_eq!(run().status.code(), Some(2));
}

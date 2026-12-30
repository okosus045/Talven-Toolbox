use std::{fs, path::PathBuf, process::Command};
use textlineindex::*;
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
#[test]
fn offsets_and_retrieval() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "α\r\nsecret\rb\n").unwrap();
    let r = index(&f).unwrap();
    assert_eq!(r.summary.lines, 3);
    assert_eq!(
        (
            r.summary.index[0].byte_length,
            r.summary.index[0].chars,
            r.summary.index[1].byte_offset
        ),
        (2, 1, 4)
    );
    assert_eq!(r.line(2).unwrap(), "secret");
    assert!(r.line(4).is_err());
}
#[test]
fn cli_default_no_text() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "synthetic-private\nnext").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_textlineindex"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
    let o = Command::new(env!("CARGO_BIN_EXE_textlineindex"))
        .arg(&f)
        .args(["--line", "1"])
        .output()
        .unwrap();
    assert!(String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
}

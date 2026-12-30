use linelengthhistogram::*;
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
#[test]
fn percentiles_and_unicode() {
    let r = inspect("α\r\n\r\nx\n123456", false).unwrap();
    assert_eq!(r.lines, 4);
    assert_eq!(r.p50, Some(1));
    assert_eq!(r.p95, Some(6));
    assert_eq!(r.longest[0].line, 4);
    assert_eq!(inspect("α", true).unwrap().max, Some(2));
    assert_eq!(inspect("", false).unwrap().p50, None);
}
#[test]
fn cli_hidden() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "synthetic-private\nshort").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_linelengthhistogram"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
}

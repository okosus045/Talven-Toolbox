use lineendingmap::*;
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
fn histogram_cli() {
    let (_t, p) = temp();
    let a = p.join("private-file");
    let b = p.join("b");
    let c = p.join("c");
    fs::write(&a, "sensitive\r\n").unwrap();
    fs::write(&b, "a\nb\rc\r\n").unwrap();
    fs::write(&c, b"binary\0").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_lineendingmap"))
        .args([&a, &b, &c])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(2));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private-file") && !s.contains("sensitive"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["histogram"]["crlf"], 1);
    assert_eq!(r["histogram"]["mixed"], 1);
    assert_eq!(r["histogram"]["unavailable"], 1);
    assert_eq!(r["total_crlf"], 2);
}
#[test]
fn no_final_line_and_missing() {
    let (_t, p) = temp();
    let a = p.join("a");
    fs::write(&a, "abc").unwrap();
    let r = inspect(&[a, p.join("missing")]).unwrap();
    assert_eq!(r.rows[0].kind, "no_endings");
    assert_eq!(r.rows[0].final_newline, Some(false));
    assert_eq!(r.unavailable, 1);
}

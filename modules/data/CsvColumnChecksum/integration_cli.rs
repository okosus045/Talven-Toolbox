use csvcolumnchecksum::*;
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
fn stable_and_unambiguous() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, "x,y\nab,c\n").unwrap();
    fs::write(&b, "\"x\",\"y\"\r\n\"ab\",\"c\"\r\n").unwrap();
    let h = checksum(&a, &[1, 2], false).unwrap().sha256;
    assert_eq!(checksum(&b, &[1, 2], false).unwrap().sha256, h);
    fs::write(&b, "x,y\na,bc\n").unwrap();
    assert_ne!(checksum(&b, &[1, 2], false).unwrap().sha256, h);
    assert_ne!(checksum(&a, &[2, 1], false).unwrap().sha256, h);
    assert_ne!(checksum(&a, &[1, 2], true).unwrap().sha256, h);
}
#[test]
fn cli_private() {
    let (_t, p) = temp();
    let a = p.join("a");
    fs::write(&a, "synthetic-private\nsecret-value").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvcolumnchecksum"))
        .arg(&a)
        .args(["--columns", "1"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("secret-value") && !s.contains("synthetic-private"));
}

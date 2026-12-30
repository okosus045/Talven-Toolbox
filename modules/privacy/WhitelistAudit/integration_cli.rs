use std::{fs, path::PathBuf, process::Command};
use whitelistaudit::*;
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
fn glob_and_literal() {
    let r = audit("foo*\nbar?\na.b", "FOO123\nbarx\na.b\naxb", true, true).unwrap();
    assert_eq!((r.allowed, r.denied), (3, 1));
    let r = audit("a*", "a*\nabc", false, false).unwrap();
    assert_eq!(r.allowed, 1);
}
#[test]
fn cli_hidden() {
    let (_t, p) = temp();
    let a = p.join("allow");
    let b = p.join("inputs");
    fs::write(&a, "synthetic-private").unwrap();
    fs::write(&b, "synthetic-private\nnot-listed").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_whitelistaudit"))
        .args([&a, &b])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
}

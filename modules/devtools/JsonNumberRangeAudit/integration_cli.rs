use jsonnumberrangeaudit::*;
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
fn ranges_and_private() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f,"{\"private-key\":[9007199254740991,9007199254740992,18446744073709551616,1e500,1e-500,0.1]}").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonnumberrangeaudit"))
        .arg(&f)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private-key") && !s.contains("9007199254740992"));
    let r = inspect(&f, true).unwrap();
    assert_eq!(r.numbers, 6);
    assert_eq!(r.counts["outside_binary64_safe_integer"], 2);
    assert_eq!(r.counts["binary64_overflow"], 1);
    assert_eq!(r.counts["binary64_underflow_to_zero"], 1);
}
#[test]
fn ambiguous_rejected() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "{\"x\":1,\"x\":2}").unwrap();
    assert!(inspect(&f, false).is_err());
}

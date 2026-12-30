use delimitedfieldcounter::*;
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
fn strict_multiline_and_blank() {
    let r = count("a,\"b\nc\"\r\n\r\n\"x\"\"y\",z,", b',', Some(2)).unwrap();
    assert_eq!(r.records, 3);
    assert_eq!(r.histogram[&1], 1);
    assert_eq!(r.histogram[&2], 1);
    assert_eq!(r.histogram[&3], 1);
    assert_eq!(r.mismatched_records, vec![2, 3]);
    for x in ["x\"y", "\"a\"b", "\"unclosed"] {
        assert!(count(x, b',', None).is_err());
    }
}
#[test]
fn cli_privacy() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a|synthetic-private\nx").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_delimitedfieldcounter"))
        .arg(&f)
        .args(["--delimiter", "pipe", "--expected", "2"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
}

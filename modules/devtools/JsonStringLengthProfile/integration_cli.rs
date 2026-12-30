use jsonstringlengthprofile::*;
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
fn nested_counts_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        r#"{"private-key":["","α","synthetic-private"],"n":123}"#,
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonstringlengthprofile"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private"));
    let r = inspect(&f, false, true).unwrap();
    assert_eq!((r.strings, r.empty, r.p50), (3, 1, Some(1)));
    assert_eq!(r.longest[0].pointer.as_deref(), Some("/private-key/2"));
    assert_eq!(inspect(&f, true, false).unwrap().p50, Some(2));
}
#[test]
fn duplicate_rejected() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, r#"{"x":"a","x":"b"}"#).unwrap();
    assert!(inspect(&f, false, false).is_err());
}

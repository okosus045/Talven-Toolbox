use duplicateidaudit::*;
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
fn composite_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("x.csv");
    fs::write(&f,"private-header,group,other\nSynthetic-ID,1,\"line\nline\"\n synthetic-id ,1,x\nSynthetic-ID,2,y\n,1,z\n").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_duplicateidaudit"))
        .arg(&f)
        .args(["--columns", "1,2", "--trim", "--ignore-case"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.to_lowercase().contains("synthetic-id"));
    assert!(!s.contains("private-header"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["groups"][0]["records"], serde_json::json!([1, 2]));
    assert_eq!(r["missing_records"], serde_json::json!([4]));
}
#[test]
fn malformed_or_invalid_column() {
    let (_t, p) = temp();
    let f = p.join("x.csv");
    fs::write(&f, "id,key\na\n").unwrap();
    assert!(audit(&f, &[1], false, false).is_err());
    assert!(audit(&f, &[3], false, false).is_err());
    assert!(audit(&f, &[1, 1], false, false).is_err());
}

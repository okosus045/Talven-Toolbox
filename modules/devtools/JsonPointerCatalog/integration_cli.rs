use jsonpointercatalog::*;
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
fn pointer_escaping_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, r#"{"a/b":{"~x":[1,"synthetic-private"]},"":true}"#).unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonpointercatalog"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("a/b") && !s.contains("synthetic-private"));
    let r = inspect(&f, true).unwrap();
    assert!(r
        .paths
        .iter()
        .any(|e| e.pointer == "/a~1b/~0x/1" && e.kind == "string"));
    assert!(r
        .paths
        .iter()
        .any(|e| e.pointer == "/" && e.kind == "boolean"));
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("synthetic-private"));
}
#[test]
fn duplicate_refused() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, r#"{"x":1,"\u0078":2}"#).unwrap();
    assert!(inspect(&f, true).is_err());
}

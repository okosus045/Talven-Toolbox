use csvrowlengthaudit::*;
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
fn logical_physical_positions() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\r\n1,\"x\ny\"\r\n2\r\n3,a,b").unwrap();
    let r = inspect(&f, None).unwrap();
    assert_eq!((r.matched_rows, r.short_rows, r.long_rows), (1, 1, 1));
    assert_eq!((r.faults[0].record, r.faults[0].first_line), (3, 4));
    assert_eq!(r.faults[1].first_line, 5);
}
#[test]
fn cli_grammar_no_values() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\n1,\"synthetic-private\"x\n2,a").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvrowlengthaudit"))
        .arg(&f)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(2));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("synthetic-private"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["grammar_fault"]["line"], 2);
    assert_eq!(r["records"], 1);
}

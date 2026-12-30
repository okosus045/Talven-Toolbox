use jsonlinesdesk::*;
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
fn syntax_type_privacy() {
    let (_t, p) = temp();
    let f = p.join("records");
    fs::write(
        &f,
        "{\"synthetic-private\":true}\n[1,2]\n\n{\"private-key\":\nfalse\n",
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonlinesdesk"))
        .arg(&f)
        .args(["--strict-blank", "--object-only"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["valid"], 1);
    assert_eq!(r["invalid"], 4);
    assert_eq!(r["blank"], 1);
}
#[test]
fn bounds_report() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, format!("\"{}\"", "a".repeat(256 * 1024))).unwrap();
    let r = validate(&f, false, false).unwrap();
    assert_eq!(r.faults[0].category, "line_size_limit");
    let out = p.join("report");
    save(&out, &r).unwrap();
    assert!(save(&out, &r).is_err());
}

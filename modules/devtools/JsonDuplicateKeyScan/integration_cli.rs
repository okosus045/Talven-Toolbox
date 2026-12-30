use jsonduplicatekeyscan::*;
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
fn nested_escaped_keys_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        "{\n\"x\": [ {\"private\":\"secret\",\n\"priv\\u0061te\": 2} ], \"private\":3\n}",
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonduplicatekeyscan"))
        .arg(&f)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("secret") && !s.contains("private"));
    let r = scan(&f, true).unwrap();
    assert_eq!(r.duplicate_count, 1);
    assert_eq!(r.duplicates[0].first.line, 2);
    assert_eq!(r.duplicates[0].repeated.line, 3);
    assert_eq!(
        r.duplicates[0].object_path.as_ref().unwrap(),
        &vec!["x", "[0]"]
    );
}
#[test]
fn invalid_and_depth() {
    let (_t, p) = temp();
    let f = p.join("a");
    for text in [
        "{\"x\":bad}".to_owned(),
        format!("{}0{}", "[".repeat(65), "]".repeat(65)),
    ] {
        fs::write(&f, text).unwrap();
        assert!(scan(&f, false).is_err());
    }
}

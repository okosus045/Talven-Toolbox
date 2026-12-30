use csvcellcharacteraudit::*;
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
fn locations_and_categories() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\na,\"x\u{200b}y\t\"\nb,\u{202e}z").unwrap();
    let r = inspect(&f, &[2]).unwrap();
    assert_eq!((r.flagged_cells, r.flagged_characters), (2, 3));
    assert_eq!(r.findings[0].scalar_index, 2);
    assert_eq!(r.findings[0].codepoint, "U+200B");
    assert_eq!(r.counts["bidi_format"], 1);
}
#[test]
fn cli_hidden() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private-header\nsynthetic-private\u{00a0}").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvcellcharacteraudit"))
        .arg(&f)
        .args(["--columns", "1"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("private"));
}

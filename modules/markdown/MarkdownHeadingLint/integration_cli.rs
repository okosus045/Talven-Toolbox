use markdownheadinglint::*;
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
fn fences_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("a.md");
    fs::write(&f,"# Private title\n### Jump\n```text\n# Ignore me\n```\nPrivate title\n=============\n    # indented\n").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_markdownheadinglint"))
        .arg(&f)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("Private title"));
    let r = inspect(&f, true).unwrap();
    assert_eq!(r.headings.len(), 3);
    assert_eq!(r.skipped_levels, 1);
    assert_eq!(r.repeated_anchor_bases, 2);
}
#[test]
fn setext_and_atx() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        "Title\n==\n## Next ##\n#not-heading\n~~~\n## ignore\n~~~~\n## Last\n",
    )
    .unwrap();
    let r = inspect(&f, true).unwrap();
    assert_eq!(r.headings.len(), 3);
    assert_eq!(r.headings[1].title.as_deref(), Some("Next"));
}

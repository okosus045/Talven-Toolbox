use filenaminglint::*;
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
fn patterns() {
    assert_eq!(
        lint(
            "foo_bar.txt\nFooBar.txt\nFOO_BAR.TXT",
            Style::Snake,
            80,
            false
        )
        .unwrap()
        .flagged,
        3
    );
    assert_eq!(
        lint("FooBar.txt", Style::Pascal, 80, true).unwrap().flagged,
        0
    );
    assert_eq!(
        lint("foo-bar.txt", Style::Kebab, 80, false)
            .unwrap()
            .flagged,
        0
    );
}
#[test]
fn cli_hidden_and_report() {
    let (_t, p) = temp();
    let f = p.join("names");
    fs::write(&f, "../synthetic-private.txt\nnormal.txt").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_filenaminglint"))
        .arg(&f)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
    let r = lint("x", Style::Snake, 1, false).unwrap();
    let out = p.join("report");
    save(&out, &r).unwrap();
    assert!(save(&out, &r).is_err());
}

use csvwhitespaceprofile::*;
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
fn whitespace_stats() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\na,\nb,\" \t\"\nc,\" x \"\nd,\"x\ny\"").unwrap();
    let r = profile(&f, &[2]).unwrap();
    let c = &r.columns[0];
    assert_eq!(
        (
            c.empty,
            c.whitespace_only,
            c.leading,
            c.trailing,
            c.contains_tab,
            c.contains_linebreak,
            c.trim_changes
        ),
        (1, 1, 2, 2, 1, 1, 2)
    );
}
#[test]
fn cli_hidden() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private-header\n synthetic-private ").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvwhitespaceprofile"))
        .arg(&f)
        .args(["--columns", "1"])
        .output()
        .unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("private"));
    assert!(profile(&f, &[2]).is_err());
}

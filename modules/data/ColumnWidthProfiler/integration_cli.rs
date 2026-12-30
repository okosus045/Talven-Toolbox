use columnwidthprofiler::*;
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
fn unicode_and_records() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,b\nα,\"a\nb\"\n,123456789\ne\u{301},x").unwrap();
    let r = profile(&f, &[1, 2]).unwrap();
    assert_eq!(r.rows, 3);
    assert_eq!(
        (
            r.columns[0].min,
            r.columns[0].max,
            r.columns[0].total_scalars
        ),
        (Some(0), 2, 3)
    );
    assert_eq!(r.columns[1].histogram, [0, 2, 1, 0, 0, 0]);
}
#[test]
fn cli_hidden_and_invalid() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private-header\nsynthetic-private").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_columnwidthprofiler"))
        .arg(&f)
        .args(["--columns", "1"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private"));
    assert!(profile(&f, &[2]).is_err());
}

use filesetdiff::*;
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
fn exact_and_casefold() {
    let a = "Straße\nremoved\nsame\nDup\ndup";
    let b = "STRASSE\nadded\nsame\nDup";
    let e = compare(a, b, false, false).unwrap();
    assert_eq!((e.added, e.removed, e.unchanged), (2, 3, 2));
    let f = compare(a, b, true, false).unwrap();
    assert_eq!(
        (
            f.added,
            f.removed,
            f.unchanged,
            f.spelling_changed,
            f.ambiguous
        ),
        (1, 1, 1, 1, 1)
    );
}
#[test]
fn cli_privacy_and_report() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, "sensitive-old").unwrap();
    fs::write(&b, "sensitive-new").unwrap();
    let out = p.join("r");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_filesetdiff"));
        cmd.args([&a, &b]).arg("--report").arg(&out);
        cmd
    };
    let o = run().output().unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("sensitive"));
    assert_eq!(run().output().unwrap().status.code(), Some(2));
}

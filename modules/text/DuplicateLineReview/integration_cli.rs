use duplicatelinereview::*;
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
fn groups_and_first_bytes() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "A \r\nB\nb\rA").unwrap();
    let r = inspect(
        &f,
        &Options {
            trim: true,
            ignore_case: true,
        },
    )
    .unwrap();
    assert_eq!(r.summary.repeated_lines, 2);
    assert_eq!(r.summary.groups[0].lines, vec![1, 4]);
    assert_eq!(r.summary.groups[1].lines, vec![2, 3]);
    let out = p.join("o");
    export(&out, &r, true).unwrap();
    assert_eq!(fs::read_to_string(&out).unwrap(), "A \r\nB\n");
    assert!(export(&out, &r, true).is_err());
}
#[test]
fn cli_hidden_and_confirm() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "synthetic-private\nsynthetic-private").unwrap();
    let out = p.join("o");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_duplicatelinereview"));
        cmd.arg(&f).arg("--output").arg(&out);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let r = run().arg("--confirm-unique").output().unwrap();
    assert!(r.status.success());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("synthetic-private"));
    assert_eq!(fs::read_to_string(&out).unwrap(), "synthetic-private\n");
}

use csvnumericstabilitycheck::*;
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
fn numeric_indicators() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "n\n9007199254740992\n1e500\n1e-500\n0.1\nNaN").unwrap();
    let r = inspect(
        &f,
        &Options {
            columns: vec![1],
            trim: false,
            include_range: false,
        },
    )
    .unwrap();
    let c = &r.columns[0];
    assert_eq!(
        (
            c.finite,
            c.invalid,
            c.overflow,
            c.underflow_zero,
            c.lexical_integer_outside_safe
        ),
        (3, 1, 1, 1, 1)
    );
    assert!(c.mixed_notation);
    assert!(c.finite_max.is_none());
}
#[test]
fn cli_hidden_and_range() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private-header\n123456.78\n2").unwrap();
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_csvnumericstabilitycheck"));
        cmd.arg(&f).args(["--columns", "1"]);
        cmd
    };
    let o = run().output().unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private-header") && !s.contains("123456.78"));
    let o = run().arg("--include-range").output().unwrap();
    assert!(String::from_utf8_lossy(&o.stdout).contains("123456.78"));
}

use std::{fs, path::PathBuf, process::Command};
use textredactionreview::*;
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
fn patterns_overlap() {
    let v =
        "email=a@example.invalid\npassword: a@example.invalid\nip=192.0.2.1\nhello synthetic-name";
    let r = redact(
        v,
        &Options {
            literals: vec!["synthetic-name".into()],
            ..Default::default()
        },
    )
    .unwrap();
    for s in ["a@example.invalid", "192.0.2.1", "synthetic-name"] {
        assert!(!r.preview.contains(s));
    }
    assert!(r.preview.contains("hello"));
    assert_eq!(r.summary.replacements.values().sum::<usize>(), 4);
}
#[test]
fn cli_default_summary_and_new_export() {
    let (_t, p) = temp();
    let f = p.join("source.txt");
    let out = p.join("out.txt");
    fs::write(&f, "Contact user@example.invalid").unwrap();
    let cmd = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_textredactionreview"));
        c.arg(&f);
        c
    };
    let r = cmd().output().unwrap();
    assert!(r.status.success());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("example.invalid"));
    assert_eq!(
        cmd()
            .arg("--output")
            .arg(&out)
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
    assert!(!out.exists());
    assert!(cmd()
        .arg("--output")
        .arg(&out)
        .arg("--confirm-review")
        .output()
        .unwrap()
        .status
        .success());
    assert_eq!(fs::read_to_string(&out).unwrap(), "Contact [REDACTED]");
    assert_eq!(
        cmd()
            .arg("--output")
            .arg(&out)
            .arg("--confirm-review")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
    assert_eq!(
        fs::read_to_string(&f).unwrap(),
        "Contact user@example.invalid"
    );
}
#[test]
fn literal_bounds() {
    assert!(redact(
        "x",
        &Options {
            literals: vec!["".into()],
            ..Default::default()
        }
    )
    .is_err());
    assert!(redact(&"a".repeat(2 * 1024 * 1024 + 1), &Options::default()).is_err());
}

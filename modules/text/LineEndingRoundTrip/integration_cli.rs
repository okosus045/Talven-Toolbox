use lineendingroundtrip::*;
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
fn roundtrip_and_payloads() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "α\r\n\r\n\tb\rc\nend").unwrap();
    let r = plan(&f, Mode::Crlf).unwrap();
    assert!(
        r.summary.original_split_roundtrip
            && r.summary.normalized_payloads_equal
            && r.summary.normalized_endings_valid
    );
    assert_eq!(
        (
            r.summary.original_crlf,
            r.summary.original_cr,
            r.summary.original_lf
        ),
        (2, 1, 1)
    );
    assert!(!r.summary.original_final_newline);
    let out = p.join("o");
    export(&out, &r, true).unwrap();
    assert_eq!(
        fs::read_to_string(&out).unwrap(),
        "α\r\n\r\n\tb\r\nc\r\nend"
    );
}
#[test]
fn cli_hidden_and_invalid() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "synthetic-private\r\n").unwrap();
    let out = p.join("o");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_lineendingroundtrip"));
        cmd.arg(&f).arg("--output").arg(&out);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-normalize").output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
    assert_eq!(
        run()
            .arg("--confirm-normalize")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
    fs::write(&f, b"\0binary").unwrap();
    assert!(plan(&f, Mode::Lf).is_err());
}

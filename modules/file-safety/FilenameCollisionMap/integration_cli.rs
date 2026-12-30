use filenamecollisionmap::*;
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
fn unicode_modes() {
    assert_eq!(
        inspect("Straße\nSTRASSE", Mode::Exact, false)
            .unwrap()
            .colliding_rows,
        0
    );
    assert_eq!(
        inspect("Straße\nSTRASSE", Mode::CaseFold, false)
            .unwrap()
            .colliding_rows,
        2
    );
    assert_eq!(
        inspect("é\ne\u{301}", Mode::Nfc, false)
            .unwrap()
            .colliding_rows,
        2
    );
    assert_eq!(
        inspect("Foo /Bar.\nfoo\\bar", Mode::WindowsLike, false)
            .unwrap()
            .colliding_rows,
        2
    );
}
#[test]
fn cli_hidden_and_report() {
    let (_t, p) = temp();
    let f = p.join("names");
    fs::write(&f, "Synthetic-Name\nsynthetic-name").unwrap();
    let o = p.join("report");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_filenamecollisionmap"));
        cmd.arg(&f).args(["--mode", "casefold", "--report"]).arg(&o);
        cmd
    };
    let r = run().output().unwrap();
    assert_eq!(r.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&r.stdout)
        .to_lowercase()
        .contains("synthetic-name"));
    assert_eq!(run().output().unwrap().status.code(), Some(2));
}

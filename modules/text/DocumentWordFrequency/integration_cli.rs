use documentwordfrequency::*;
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
fn unicode_fold() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "Straße STRASSE é e\u{301} alpha").unwrap();
    let r = inspect(&f, false, true, 10).unwrap();
    assert_eq!((r.total_tokens, r.distinct_tokens), (5, 3));
    assert!(r
        .entries
        .iter()
        .any(|e| e.token.as_deref() == Some("strasse") && e.frequency == 2));
    assert!(r
        .entries
        .iter()
        .any(|e| e.token.as_deref() == Some("é") && e.frequency == 2));
}
#[test]
fn cli_hidden() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "syntheticprivate syntheticprivate").unwrap();
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_documentwordfrequency"));
        cmd.arg(&f);
        cmd
    };
    let o = run().output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("syntheticprivate"));
    assert!(
        String::from_utf8_lossy(&run().arg("--reveal-tokens").output().unwrap().stdout)
            .contains("syntheticprivate")
    );
}

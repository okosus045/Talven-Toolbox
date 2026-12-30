use csvformulaguard::*;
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
fn detect_and_export() {
    let (_t, p) = temp();
    let f = p.join("a.csv");
    fs::write(
        &f,
        "id,note\n1,\" =synthetic-private\"\n2,normal\n3,-12\n4,\"\ttext\"\n",
    )
    .unwrap();
    let r = inspect(&f, b',').unwrap();
    assert_eq!(r.report.flagged, 3);
    assert!(!serde_json::to_string(&r.report)
        .unwrap()
        .contains("synthetic-private"));
    let o = p.join("clean.csv");
    assert!(export(&o, &r, false).is_err());
    assert!(!o.exists());
    export(&o, &r, true).unwrap();
    let content = fs::read_to_string(&o).unwrap();
    assert!(content.contains("' =synthetic-private"));
    assert!(content.contains("'-12"));
    assert!(content.contains("\"normal\""));
    assert!(export(&o, &r, true).is_err());
}
#[test]
fn cli_semicolon() {
    let (_t, p) = temp();
    let f = p.join("a.csv");
    fs::write(&f, "id;note\n1;@synthetic\n").unwrap();
    let out = p.join("out.csv");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_csvformulaguard"));
        c.arg(&f)
            .args(["--delimiter", "semicolon", "--output"])
            .arg(&out);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    assert_eq!(
        run()
            .arg("--confirm-export")
            .output()
            .unwrap()
            .status
            .code(),
        Some(1)
    );
    assert!(out.exists());
    assert!(fs::read_to_string(&f).unwrap().contains("@synthetic"));
}

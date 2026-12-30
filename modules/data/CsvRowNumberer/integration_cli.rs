use csvrownumberer::*;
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
fn multiline_record_cli() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\nA,\"one\ntwo\"\nB,=synthetic").unwrap();
    let out = p.join("o");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_csvrownumberer"));
        cmd.arg(&f)
            .args(["--start", "10", "--step", "5", "--front", "--output"])
            .arg(&out);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-numbering").output().unwrap();
    assert!(o.status.success());
    let r: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r["rows"], 2);
    assert_eq!(r["last"], 15);
    assert_eq!(r["formula_like_fields"], 1);
    assert!(fs::read_to_string(&out)
        .unwrap()
        .contains("\"15\",\"B\",\"=synthetic\""));
    assert_eq!(
        run()
            .arg("--confirm-numbering")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}
#[test]
fn overflow_and_conflict() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id\n1\n2").unwrap();
    assert!(plan(
        &f,
        &Options {
            header: "ID".into(),
            start: 1,
            step: 1,
            front: false
        }
    )
    .is_err());
    assert!(plan(
        &f,
        &Options {
            header: "n".into(),
            start: u64::MAX,
            step: 1,
            front: false
        }
    )
    .is_err());
}

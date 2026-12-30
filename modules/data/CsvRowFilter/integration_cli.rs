use csvrowfilter::*;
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
fn filter_cli() {
    let (_t, p) = temp();
    let f = p.join("a.csv");
    fs::write(&f, "id,note\nA,\"one,two\"\n b ,=synthetic\nB,x\n").unwrap();
    let out = p.join("out.csv");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_csvrowfilter"));
        c.arg(&f)
            .args([
                "--column",
                "1",
                "--value",
                "B",
                "--trim",
                "--ignore-case",
                "--output",
            ])
            .arg(&out);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-filter").output().unwrap();
    assert!(o.status.success());
    let r: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r["selected_rows"], 2);
    assert_eq!(r["formula_like_fields"], 1);
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic"));
    assert!(fs::read_to_string(&out).unwrap().contains("\"B\",\"x\""));
    assert_eq!(
        run()
            .arg("--confirm-filter")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}
#[test]
fn empty_and_invalid() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "id,note\na,\nb,hi").unwrap();
    let mut pred = Predicate {
        column: 2,
        op: Op::Empty,
        value: "".into(),
        ignore_case: false,
        trim: false,
    };
    assert_eq!(plan(&f, &pred).unwrap().summary.selected_rows, 1);
    pred.column = 3;
    assert!(plan(&f, &pred).is_err());
}

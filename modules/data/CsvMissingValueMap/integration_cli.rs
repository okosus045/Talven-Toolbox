use csvmissingvaluemap::*;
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
fn markers_and_rows() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,b\n,NA\nx,y\n nA ,z").unwrap();
    let r = inspect(
        &f,
        &Options {
            columns: vec![1, 2],
            markers: vec!["".into(), "NA".into()],
            trim: true,
            ignore_case: true,
        },
    )
    .unwrap();
    assert_eq!((r.complete_rows, r.incomplete_rows), (1, 2));
    assert_eq!(r.columns[0].missing, 2);
    assert_eq!(r.detail[0].missing_columns, vec![1, 2]);
}
#[test]
fn cli_hidden_and_default() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private-header,other\nsynthetic-private,\n").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvmissingvaluemap"))
        .arg(&f)
        .args(["--columns", "1,2"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["incomplete_rows"], 1);
}

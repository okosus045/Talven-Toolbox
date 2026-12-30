use jsonobjectkeysort::*;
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
fn sort_precision_cli() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        r#"{"z":1234567890123456789012345,"a":[{"y":"synthetic-private","b":0}]}"#,
    )
    .unwrap();
    let o = p.join("copy");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_jsonobjectkeysort"));
        cmd.arg(&f).arg("--compact").arg("--output").arg(&o);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let r = run().arg("--confirm-sort").output().unwrap();
    assert!(r.status.success(), "{:?}", r);
    assert!(!String::from_utf8_lossy(&r.stdout).contains("synthetic-private"));
    assert_eq!(
        fs::read_to_string(&o).unwrap(),
        "{\"a\":[{\"b\":0,\"y\":\"synthetic-private\"}],\"z\":1234567890123456789012345}\n"
    );
    assert_eq!(
        run().arg("--confirm-sort").output().unwrap().status.code(),
        Some(2)
    );
}
#[test]
fn nested_duplicates_refused() {
    let (_t, p) = temp();
    let f = p.join("a");
    for s in [r#"{"a":[{"x":1,"\u0078":2}]}"#, r#"{"b":1,"b":2}"#] {
        fs::write(&f, s).unwrap();
        assert!(plan(&f, false).is_err());
    }
}
#[test]
fn reserved_parser_keys_refused() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, r#"{"$serde_json::private::Number":"123","other":1}"#).unwrap();
    assert!(plan(&f, false).is_err());
}

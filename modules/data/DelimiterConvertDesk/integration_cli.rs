use delimiterconvertdesk::*;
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
fn field_preservation_cli() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,\"b,c\"\r\n\"x\"\"y\nz\",=synthetic\r").unwrap();
    let o = p.join("out");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_delimiterconvertdesk"));
        cmd.arg(&f)
            .args(["--from", "comma", "--to", "tab", "--output"])
            .arg(&o);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let r = run().arg("--confirm-conversion").output().unwrap();
    assert!(r.status.success());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("synthetic"));
    assert_eq!(
        fs::read_to_string(&o).unwrap(),
        "\"a\"\t\"b,c\"\n\"x\"\"y\nz\"\t\"=synthetic\"\n"
    );
    assert_eq!(
        run()
            .arg("--confirm-conversion")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}
#[test]
fn strict_invalid() {
    let (_t, p) = temp();
    let f = p.join("a");
    for text in ["a\"b,c", "\"a\"x,b", "\"unclosed"] {
        fs::write(&f, text).unwrap();
        assert!(plan(&f, b',', b';').is_err());
    }
}

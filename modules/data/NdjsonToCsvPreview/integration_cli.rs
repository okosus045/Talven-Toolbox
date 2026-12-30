use ndjsontocsvpreview::*;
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
fn scalar_conversion_cli() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        "{\"id\":1234567890123456789012345,\"note\":\"=synthetic\"}\n{\"id\":null}\n",
    )
    .unwrap();
    let out = p.join("o");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_ndjsontocsvpreview"));
        c.arg(&f)
            .args([
                "--field",
                "id",
                "--field",
                "note",
                "--missing-empty",
                "--output",
            ])
            .arg(&out);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-conversion").output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic"));
    let s = fs::read_to_string(&out).unwrap();
    assert!(s.contains("1234567890123456789012345") && s.contains("=synthetic"));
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
fn nested_duplicate_missing() {
    let (_t, p) = temp();
    let f = p.join("a");
    for s in ["{\"id\":1,\"id\":2}", "{\"id\":[]}", "{\"x\":1}"] {
        fs::write(&f, s).unwrap();
        assert!(plan(&f, &["id".into()], false).is_err());
    }
}

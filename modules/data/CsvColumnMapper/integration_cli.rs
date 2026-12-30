use csvcolumnmapper::*;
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
fn reorder_and_no_overwrite_cli() {
    let (_t, p) = temp();
    let f = p.join("a.csv");
    fs::write(&f, "a,b,c\n1,\"x,y\",=synthetic\n").unwrap();
    let out = p.join("copy.csv");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_csvcolumnmapper"));
        c.arg(&f)
            .args(["--column", "3:Last", "--column", "2:Middle", "--output"])
            .arg(&out);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-mapping").output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic"));
    let s = fs::read_to_string(&out).unwrap();
    assert!(s.contains("\"Last\",\"Middle\"") && s.contains("\"=synthetic\",\"x,y\""));
    assert_eq!(
        run()
            .arg("--confirm-mapping")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}
#[test]
fn mapping_invalid() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,b\n1,2").unwrap();
    assert!(plan(&f, &[mapping("1:x").unwrap(), mapping("2:X").unwrap()]).is_err());
    assert!(plan(&f, &[mapping("3:x").unwrap()]).is_err());
}

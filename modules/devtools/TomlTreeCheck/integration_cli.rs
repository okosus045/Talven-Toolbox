use std::{fs, path::PathBuf, process::Command};
use tomltreecheck::*;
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
fn structure_private_values() {
    let (_t, p) = temp();
    let f = p.join("settings.toml");
    fs::write(
        &f,
        "[private_table]\nkey = 'synthetic-private-value'\narr=[1,true]\n",
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_tomltreecheck"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private_table") && !s.contains("synthetic-private"));
    let r = inspect(&f, true).unwrap();
    assert!(r
        .tree
        .iter()
        .any(|n| n.path == vec!["private_table", "key"]));
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("synthetic-private"));
}
#[test]
fn strict_duplicate_and_new_report() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "x=1\nx=2").unwrap();
    assert!(inspect(&f, false).is_err());
    fs::write(&f, "x=1").unwrap();
    let r = inspect(&f, false).unwrap();
    let out = p.join("r");
    save(&out, &r).unwrap();
    assert!(save(&out, &r).is_err());
}

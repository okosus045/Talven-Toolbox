use checklistproof::*;
use serde_json::json;
use sha2::{Digest, Sha256};
use std::fs;
fn check(files: serde_json::Value) -> Checklist {
    serde_json::from_value(json!({"version":1,"files":files})).unwrap()
}
fn digest(b: &[u8]) -> String {
    format!("{:x}", Sha256::digest(b))
}
fn sample() -> tempfile::TempDir {
    tempfile::tempdir().unwrap()
}
#[test]
fn normal() {
    assert!(validate(check(json!([{"path":"folder/readme.txt"}]))).is_ok());
}
#[test]
fn unsafe_paths() {
    for p in [
        "../secret",
        "/absolute",
        "C:/file",
        "folder\\file",
        "a//b",
        "a/./b",
        "a/../b",
        "x:stream",
        "CON.txt",
        "a/nul",
        "name.",
        "name ",
        "a\0b",
    ] {
        assert!(validate(check(json!([{"path":p}]))).is_err(), "{p}");
    }
}
#[test]
fn duplicate() {
    assert!(validate(check(json!([{"path":"Foo"},{"path":"foo"}]))).is_err());
}
#[test]
fn nfc() {
    assert!(validate(check(json!([{"path":"é"},{"path":"e\u{301}"}]))).is_err());
}
#[test]
fn casefold() {
    assert!(validate(check(json!([{"path":"Straße"},{"path":"STRASSE"}]))).is_err());
}
#[test]
fn ancestor() {
    assert!(validate(check(json!([{"path":"a"},{"path":"a/b"}]))).is_err());
}
#[test]
fn bad_hash() {
    assert!(validate(check(json!([{"path":"a","sha256":"abc"}]))).is_err());
}
#[test]
fn manual_default() {
    let c: Checklist =
        serde_json::from_value(json!({"version":1,"manual":[{"text":"Review"}]})).unwrap();
    assert!(!validate(c).unwrap().manual[0].checked);
}
#[test]
fn invalid_manual() {
    assert!(serde_json::from_value::<Checklist>(
        json!({"version":1,"manual":[{"text":"Review","checked":"yes"}]})
    )
    .is_err());
}
#[test]
fn duplicate_json() {
    let d = sample();
    let p = d.path().join("list.json");
    fs::write(&p, r#"{"version":1,"version":1}"#).unwrap();
    assert!(load(&p).is_err());
}
#[test]
fn no_overwrite() {
    let d = sample();
    let p = d.path().join("list.json");
    save_new(&p, &json!({"a":1})).unwrap();
    assert!(save_new(&p, &json!({"a":2})).is_err());
    assert!(fs::read_to_string(p).unwrap().contains('1'));
}
#[test]
fn presence_extra_missing() {
    let d = sample();
    fs::write(d.path().join("a"), b"a").unwrap();
    fs::write(d.path().join("extra"), b"x").unwrap();
    let r = audit(d.path(), &check(json!([{"path":"a"},{"path":"missing"}]))).unwrap();
    assert_eq!(r.counts["present-unverified"], 1);
    assert_eq!(r.counts["missing"], 1);
    assert_eq!(r.counts["extra"], 1);
}
#[test]
fn hash_match() {
    let d = sample();
    fs::write(d.path().join("a"), b"abc").unwrap();
    let r = audit(
        d.path(),
        &check(json!([{"path":"a","sha256":digest(b"abc")}])),
    )
    .unwrap();
    assert_eq!(r.counts["hash-match"], 1);
}
#[test]
fn hash_mismatch() {
    let d = sample();
    fs::write(d.path().join("a"), b"abc").unwrap();
    let r = audit(
        d.path(),
        &check(json!([{"path":"a","sha256":digest(b"xyz")}])),
    )
    .unwrap();
    assert_eq!(r.counts["hash-mismatch"], 1);
}
#[test]
fn no_hash_without_requirement() {
    let d = sample();
    let f = fs::File::create(d.path().join("big")).unwrap();
    f.set_len(300 * 1024 * 1024).unwrap();
    let r = audit(d.path(), &check(json!([{"path":"big"}]))).unwrap();
    assert_eq!(r.counts["present-unverified"], 1);
}
#[test]
fn hash_budget() {
    let d = sample();
    let f = fs::File::create(d.path().join("big")).unwrap();
    f.set_len(300 * 1024 * 1024).unwrap();
    let r = audit(
        d.path(),
        &check(json!([{"path":"big","sha256":digest(b"x")}])),
    )
    .unwrap();
    assert_eq!(r.counts["unknown"], 1);
}
#[test]
fn wrong_type() {
    let d = sample();
    fs::create_dir(d.path().join("a")).unwrap();
    let r = audit(d.path(), &check(json!([{"path":"a"}]))).unwrap();
    assert_eq!(r.counts["unknown"], 1);
}
#[cfg(unix)]
#[test]
fn link() {
    let d = sample();
    std::os::unix::fs::symlink("/dev/null", d.path().join("a")).unwrap();
    let r = audit(d.path(), &check(json!([{"path":"a"}]))).unwrap();
    assert_eq!(r.counts["unknown"], 1);
}
#[test]
fn incomplete() {
    let d = sample();
    let mut p = d.path().to_path_buf();
    for _ in 0..64 {
        p.push("d");
        fs::create_dir(&p).unwrap();
    }
    let r = audit(d.path(), &check(json!([{"path":"missing"}]))).unwrap();
    assert!(!r.inventory_complete);
    assert_eq!(r.counts["unknown"], 1);
}
#[test]
fn privacy() {
    let d = sample();
    fs::write(d.path().join("a"), b"PRIVATE").unwrap();
    let r = audit(d.path(), &check(json!([{"path":"a"}]))).unwrap();
    let s = serde_json::to_string(&r).unwrap();
    assert!(!s.contains("PRIVATE"));
    assert!(!s.contains(d.path().to_str().unwrap()));
}
#[test]
fn cli_manual() {
    let d = sample();
    let p = d.path().join("req.json");
    fs::write(&p, r#"{"version":1,"manual":[{"text":"Review"}]}"#).unwrap();
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_checklistproof"))
        .args([
            "--checklist",
            p.to_str().unwrap(),
            "--folder",
            d.path().to_str().unwrap(),
            "--check-manual",
            "1",
        ])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["manual"][0]["checked"], true);
}
#[test]
fn null_hash() {
    assert!(serde_json::from_value::<Checklist>(
        json!({"version":1,"files":[{"path":"a","sha256":null}]})
    )
    .is_err());
}

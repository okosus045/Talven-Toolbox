use batchhashverifier::*;
use sha2::{Digest, Sha256};
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
fn h(s: &str) -> String {
    format!("{:x}", Sha256::digest(s))
}
#[test]
fn match_mismatch_missing_cli() {
    let (_t, p) = temp();
    let root = p.join("root");
    fs::create_dir(&root).unwrap();
    fs::write(root.join("secret-name"), "ok").unwrap();
    fs::write(root.join("changed"), "different").unwrap();
    let m = p.join("sums");
    fs::write(
        &m,
        format!(
            "{}  secret-name\n{}  changed\n{}  missing",
            h("ok"),
            h("expected"),
            h("missing")
        ),
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_batchhashverifier"))
        .args([&root, &m])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(2));
    let r: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r["matched"], 1);
    assert_eq!(r["mismatch"], 1);
    assert_eq!(r["unavailable"], 1);
    assert!(!String::from_utf8_lossy(&o.stdout).contains("secret-name"));
}
#[test]
fn rejects_paths_and_cancel() {
    let (_t, p) = temp();
    let m = p.join("sums");
    for n in ["../outside", "a:b", "CON", "/abs"] {
        fs::write(&m, format!("{}  {n}", h("x"))).unwrap();
        assert!(verify(&p, &m, false, &AtomicBool::new(false), |_, _| {}).is_err());
    }
    fs::write(&m, format!("{}  legit", h("x"))).unwrap();
    let r = verify(&p, &m, false, &AtomicBool::new(true), |_, _| {}).unwrap();
    assert!(r.cancelled && r.rows.is_empty());
}
#[cfg(unix)]
#[test]
fn links_not_read() {
    let (_t, p) = temp();
    let root = p.join("root");
    fs::create_dir(&root).unwrap();
    fs::write(p.join("x"), "x").unwrap();
    std::os::unix::fs::symlink(p.join("x"), root.join("link")).unwrap();
    let m = p.join("sums");
    fs::write(&m, format!("{}  link", h("x"))).unwrap();
    let r = verify(&root, &m, false, &AtomicBool::new(false), |_, _| {}).unwrap();
    assert_eq!(r.unavailable, 1);
    assert_eq!(r.total_bytes, 0);
}

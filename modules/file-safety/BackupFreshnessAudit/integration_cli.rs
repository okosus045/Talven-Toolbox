use backupfreshnessaudit::*;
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
fn actual_cli_dates_and_privacy() {
    let (_t, p) = temp();
    let f = p.join("manifest");
    fs::write(&f,r#"[{"label":"private-alpha","last_success":"2024-02-29","max_age_days":1},{"label":"private-beta","last_success":"2024-02-28","max_age_days":1},{"label":"private-gamma","last_success":null,"max_age_days":7},{"label":"private-delta","last_success":"2024-03-02","max_age_days":7}]"#).unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_backupfreshnessaudit"))
        .arg(&f)
        .args(["--as-of", "2024-03-01"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let a: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    for key in ["fresh", "stale", "unknown", "future"] {
        assert_eq!(a[key], 1)
    }
    assert!(!String::from_utf8_lossy(&o.stdout).contains("private-"));
}
#[test]
fn invalid_manifest_and_report() {
    let (_t, p) = temp();
    let f = p.join("m");
    fs::write(
        &f,
        r#"[{"label":"a","last_success":"2024-02-30","max_age_days":1}]"#,
    )
    .unwrap();
    assert!(audit(&f, "2024-03-01", false).is_err());
    fs::write(
        &f,
        r#"[{"label":"a","last_success":null,"max_age_days":1}]"#,
    )
    .unwrap();
    let r = audit(&f, "2024-03-01", true).unwrap();
    let o = p.join("report");
    save(&o, &r).unwrap();
    assert!(save(&o, &r).is_err());
}

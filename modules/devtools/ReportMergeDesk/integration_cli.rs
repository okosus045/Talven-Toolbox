use reportmergedesk::*;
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
fn conflict_preview_and_export() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, r#"{"x":1,"private-conflict":"secret-a","same":true}"#).unwrap();
    fs::write(&b, r#"{"y":2,"private-conflict":"secret-b","same":true}"#).unwrap();
    let out = p.join("out");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_reportmergedesk"));
        cmd.args([&a, &b])
            .arg("--output")
            .arg(&out)
            .arg("--confirm-merge");
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    assert!(!out.exists());
    let o = run().arg("--omit-conflicts").output().unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(!String::from_utf8_lossy(&o.stdout).contains("private-conflict"));
    let merged: serde_json::Value = serde_json::from_slice(&fs::read(&out).unwrap()).unwrap();
    assert_eq!(merged, serde_json::json!({"x":1,"y":2,"same":true}));
    assert_eq!(
        run()
            .arg("--omit-conflicts")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}
#[test]
fn strict_top_level_and_duplicate_source() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, r#"{"x":1,"x":2}"#).unwrap();
    fs::write(&b, "{}").unwrap();
    assert!(plan(&[a.clone(), b.clone()], false).is_err());
    assert!(plan(&[b.clone(), b], false).is_err());
}

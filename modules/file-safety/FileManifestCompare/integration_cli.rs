use std::{fs, process::Command};
const H: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const J: &str = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
#[test]
fn changes_and_privacy() {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, format!("{H}  removed\n{H}  changed\n{H}  same")).unwrap();
    fs::write(
        &b,
        serde_json::json!({"added":H,"changed":J,"same":H}).to_string(),
    )
    .unwrap();
    let run = |names| {
        let mut c = Command::new(env!("CARGO_BIN_EXE_filemanifestcompare"));
        c.args([&a, &b]);
        if names {
            c.arg("--include-names");
        }
        c.output().unwrap()
    };
    let o = run(false);
    assert!(o.status.success(), "{:?}", o);
    let d: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    for key in ["added", "removed", "changed", "unchanged"] {
        assert_eq!(d[key], 1)
    }
    assert_eq!(d["records"], serde_json::json!([]));
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(&run(true).stdout).unwrap()["records"]
            .as_array()
            .unwrap()
            .len(),
        3
    );
}
#[test]
fn rejects_bad_paths_and_duplicates() {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&b, "").unwrap();
    for data in [
        format!("{H}  ../x"),
        format!("{H}  A\n{H}  a"),
        format!("{{\"x\":\"{H}\",\"x\":\"{H}\"}}"),
    ] {
        fs::write(&a, data).unwrap();
        assert_eq!(
            Command::new(env!("CARGO_BIN_EXE_filemanifestcompare"))
                .args([&a, &b])
                .status()
                .unwrap()
                .code(),
            Some(2)
        );
    }
}

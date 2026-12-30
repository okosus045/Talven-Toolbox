use jsonbooleanprofile::*;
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
fn aggregate_array_paths() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f,r#"[{"private-key":true},{"private-key":false},{"private-key":null},{"private-key":"synthetic-private"},{}]"#).unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_jsonbooleanprofile"))
        .arg(&f)
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private"));
    let r = inspect(&f, true).unwrap();
    assert_eq!((r.true_count, r.false_count, r.null_count), (1, 1, 1));
    assert_eq!(r.groups.len(), 1);
    assert_eq!(r.groups[0].counts.other_count, 1);
    assert_eq!(
        r.groups[0].path.as_ref().unwrap(),
        &vec![Segment::ArrayItem, Segment::ObjectKey("private-key".into())]
    );
}
#[test]
fn duplicate_rejected() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, r#"{"x":true,"x":false}"#).unwrap();
    assert!(inspect(&f, false).is_err());
}

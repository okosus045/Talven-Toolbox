use inisectionmergepreview::*;
#[test]
fn conflict() {
    let a = parse("root=left\n[a]\nx= private=1\ny=z").unwrap();
    let b = parse("root=right\n[a]\nx=new-secret\ny=z\n[b]\nz=q").unwrap();
    let r = preview(&a, &b);
    assert_eq!(
        (r.conflicts.len(), r.identical_keys, r.right_only_keys),
        (2, 1, 1)
    );
    assert!(!serde_json::to_string(&r).unwrap().contains("new-secret"));
    assert!(merge(&a, &b, "error").is_err());
    let l = merge(&a, &b, "left").unwrap();
    assert!(l.contains("x= private=1"));
    assert!(merge(&a, &b, "right").unwrap().contains("x=new-secret"))
}
#[test]
fn duplicates() {
    assert!(parse("[a]\nx=1\nx=2").is_err());
    assert!(parse("[a]\n[a]").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.ini");
    let b = d.path().join("b.ini");
    let o = d.path().join("merged.ini");
    std::fs::write(&a, "x=1").unwrap();
    std::fs::write(&b, "x=2").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_inisectionmergepreview"))
            .arg(&a)
            .arg(&b)
            .args(["--conflict", "right", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(std::fs::read_to_string(o).unwrap().contains("x=2"))
}

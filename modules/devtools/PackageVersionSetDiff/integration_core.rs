use packageversionsetdiff::*;
#[test]
fn changes() {
    let a = parse("a=1.0.0\nb=2.0.0\nc=1.2.3+old\nd=1.0.0\ne=1.0.0").unwrap();
    let b = parse("a=1.0.1\nb=1.0.0\nc=1.2.3+new\ne=1.0.0\nf=1.2.3").unwrap();
    let r = compare(&a, &b, true);
    assert_eq!(
        (
            r.added,
            r.removed,
            r.upgraded,
            r.downgraded,
            r.metadata_only,
            r.unchanged
        ),
        (1, 1, 1, 1, 1, 1)
    );
    assert!(compare(&a, &b, false).changes.is_none())
}
#[test]
fn invalid() {
    assert!(parse("a=1.2.3\na=2.0.0").is_err());
    assert!(parse("a=private-token").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("old");
    let b = d.path().join("new");
    let o = d.path().join("r.json");
    std::fs::write(&a, "private-name=1.0.0").unwrap();
    std::fs::write(&b, "private-name=2.0.0").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_packageversionsetdiff"))
            .arg(&a)
            .arg(&b)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-name"));
}

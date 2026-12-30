use tomlsectiondiff::*;
#[test]
fn changes() {
    let a = parse("a=1\nb='private'\nc=[1,2]\n[d]\nx=true").unwrap();
    let b = parse("a='1'\nb='new-secret'\nc=[1,3]\n[d]\ny=true").unwrap();
    let r = compare(&a, &b, true).unwrap();
    assert_eq!(
        (r.added, r.removed, r.type_changed, r.value_changed),
        (1, 1, 1, 2)
    );
    assert!(!serde_json::to_string(&r).unwrap().contains("new-secret"))
}
#[test]
fn strict() {
    assert!(parse("a=1\na=2").is_err());
    let a = parse("x=nan\n\"a.b\"=1\n[a]\nb=2").unwrap();
    let r = compare(&a, &a, false).unwrap();
    assert_eq!(r.value_changed, 0);
    assert_eq!(r.old_paths, 4)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.toml");
    let b = d.path().join("b.toml");
    let o = d.path().join("r.json");
    std::fs::write(&a, "private_key=1").unwrap();
    std::fs::write(&b, "private_key=2").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_tomlsectiondiff"))
            .arg(&a)
            .arg(&b)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private_key"))
}

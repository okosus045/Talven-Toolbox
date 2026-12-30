use tomldependencyindex::*;
const S:&str="[dependencies]\nfoo='1.2'\nlocal={path='../private-directory',optional=true}\nremote={git='https://private-token@example.test/repo',version='not-secret-valid'}\n[workspace.dependencies]\nbase='2'\n[target.'cfg(unix)'.dev-dependencies]\nhelper={workspace=true}\n";
#[test]
fn sources() {
    let r = index(S).unwrap();
    assert_eq!(r.count, 5);
    assert_eq!(r.source_counts["git"], 1);
    assert_eq!(r.source_counts["path"], 1);
    assert_eq!(r.source_counts["workspace"], 1);
    assert_eq!(r.invalid_versions, 1);
    let j = serde_json::to_string(&r).unwrap();
    for s in [
        "private-token",
        "private-directory",
        "not-secret-valid",
        "cfg(unix)",
    ] {
        assert!(!j.contains(s))
    }
}
#[test]
fn bad() {
    assert!(index("[dependencies]\na=1").is_err());
    assert!(index("[dependencies]\na='1'\na='2'").is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("Cargo.toml");
    let o = d.path().join("r.json");
    std::fs::write(&p, S).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_tomldependencyindex"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-token"));
}

use cargoworkspacesketch::*;
#[test]
fn sample() {
    let r = analyze(
        r#"crates/a
crates/a/tools
app"#,
        "",
    )
    .unwrap();
    assert_eq!(r["members"], 3);
    assert_eq!(r["nested_members_case_folded"].as_array().unwrap().len(), 1);
    assert!(r["workspace_toml"]
        .as_str()
        .unwrap()
        .contains("[workspace]"));
}
#[test]
fn edge() {
    assert!(analyze("a\nA", "").is_err());
    assert!(analyze("../a", "").is_err());
    assert!(analyze("COM1/a", "").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let f = d.path().join("input.txt");
    let o = d.path().join("report.json");
    std::fs::write(
        &f,
        r#"crates/a
crates/a/tools
app"#,
    )
    .unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_cargoworkspacesketch"))
            .arg(&f)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    let x = run();
    assert!(
        x.status.success(),
        "{:?}",
        String::from_utf8_lossy(&x.stderr)
    );
    let b = std::fs::read(&o).unwrap();
    assert!(serde_json::from_slice::<serde_json::Value>(&b).is_ok());
    assert!(!run().status.success());
    assert_eq!(std::fs::read(&o).unwrap(), b);
}

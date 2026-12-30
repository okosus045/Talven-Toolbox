use csvnumberprecisionlab::*;
#[test]
fn sample() {
    let r = analyze(
        r#"0.5
0.1
9007199254740993
invalid"#,
        "",
    )
    .unwrap();
    assert_eq!(r["exact_binary64"], 1);
    assert_eq!(r["not_exact_binary64"], 2);
    assert_eq!(r["invalid"], 1);
}
#[test]
fn edge() {
    assert_eq!(
        analyze("9007199254740994\n-0.00\n0.125\n1.2e3", "").unwrap()["exact_binary64"],
        3
    );
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let f = d.path().join("input.txt");
    let o = d.path().join("report.json");
    std::fs::write(
        &f,
        r#"0.5
0.1
9007199254740993
invalid"#,
    )
    .unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvnumberprecisionlab"))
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

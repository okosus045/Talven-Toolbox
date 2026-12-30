use jsondepthlimiter::*;
#[test]
fn sample() {
    let r = analyze(r#"{"private":{"a":[1,2]}}"#, "").unwrap();
    assert_eq!(r["nodes"], 5);
    assert_eq!(r["max_depth"], 3);
    assert!(!r.to_string().contains("private"));
}
#[test]
fn edge() {
    assert!(analyze(r#"{"a":1,"a":2}"#, "").is_err());
    assert!(analyze("[]", "101").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let f = d.path().join("input.txt");
    let o = d.path().join("report.json");
    std::fs::write(&f, r#"{"private":{"a":[1,2]}}"#).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_jsondepthlimiter"))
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

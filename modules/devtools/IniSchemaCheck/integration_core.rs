use inischemacheck::*;
const SC: &str = r#"{"sections":{"server":{"port":{"type":"integer","required":true,"min":1,"max":65535},"enabled":{"type":"boolean"}}}}"#;
#[test]
fn valid() {
    assert!(
        check(
            "[server]\nport=443\nenabled=true",
            &parse_schema(SC).unwrap()
        )
        .unwrap()
        .valid
    )
}
#[test]
fn errors_private() {
    let r = check(
        "[server]\nport=70000\nenabled=secret-value\nunknown=password\nport=1",
        &parse_schema(SC).unwrap(),
    )
    .unwrap();
    assert!(!r.valid);
    assert_eq!(r.issues.len(), 4);
    let s = serde_json::to_string(&r).unwrap();
    assert!(!s.contains("secret-value"));
    assert!(!s.contains("password"));
}
#[test]
fn missing_and_duplicate() {
    let r = check("[server]\n[server]", &parse_schema(SC).unwrap()).unwrap();
    assert!(r.issues.iter().any(|i| i.code == "required-key-missing"));
    assert!(r.issues.iter().any(|i| i.code == "duplicate-section"));
    assert!(parse_schema(r#"{"sections":{},"sections":{}}"#).is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let ini = d.path().join("config.ini");
    let schema = d.path().join("schema.json");
    let out = d.path().join("out.json");
    std::fs::write(&ini, "[server]\nport=443").unwrap();
    std::fs::write(&schema, SC).unwrap();
    let r = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_inischemacheck"))
            .arg(&ini)
            .arg("--schema")
            .arg(&schema)
            .arg("--output")
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(r().status.success());
    assert!(!r().status.success());
}

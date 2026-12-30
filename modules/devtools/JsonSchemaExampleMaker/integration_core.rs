use jsonschemaexamplemaker::*;
#[test]
fn object() {
    let v = generate(EXAMPLE).unwrap();
    assert_eq!(v["name"], "xxx");
    assert_eq!(v["quantity"], 1);
    assert_eq!(v["active"], false)
}
#[test]
fn array() {
    let v=generate(r#"{"type":"array","minItems":2,"maxItems":3,"items":{"type":"integer","minimum":-4,"maximum":-2}}"#).unwrap();
    assert_eq!(v, serde_json::json!([-2, -2]));
}
#[test]
fn fail_closed() {
    for s in [
        r#"{"type":"string","pattern":"abc"}"#,
        r#"{"type":"object","properties":{"optional":{"type":"string","format":"email"}}}"#,
        r#"{"type":"integer","minimum":0.1,"maximum":0.9}"#,
        r#"{"$ref":"https://example.test/never-fetch","type":"object"}"#,
        r#"{"type":"object","type":"string"}"#,
    ] {
        assert!(generate(s).is_err(), "{s}")
    }
}
#[test]
fn limits() {
    let s = r#"{"type":"array","minItems":100,"items":{"type":"array","minItems":100,"items":{"type":"array","minItems":100,"items":{"type":"string","minLength":100}}}}"#;
    assert!(generate(s).is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("schema.json");
    let o = d.path().join("out.json");
    std::fs::write(&p, EXAMPLE).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_jsonschemaexamplemaker"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let v: serde_json::Value = serde_json::from_slice(&std::fs::read(o).unwrap()).unwrap();
    assert_eq!(v["name"], "xxx")
}
#[test]
fn fractional_bounds_fail_closed() {
    assert!(generate(r#"{"type":"number","minimum":1.0000000000000001}"#).is_err());
    assert!(generate(r#"{"type":"number","minimum":1e0}"#).is_err());
}

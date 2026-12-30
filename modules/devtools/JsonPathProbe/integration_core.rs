use jsonpathprobe::*;
#[test]
fn selection() {
    let v = parse(r#"{"a/b":{"~x":[null,42]},"":1}"#).unwrap();
    assert_eq!(select(&v, "/a~1b/~0x/1").unwrap().unwrap(), 42);
    assert!(probe(&v, "/a~1b/~0x/0", true).unwrap().value_included);
    assert!(!probe(&v, "/none", false).unwrap().found);
    assert_eq!(select(&v, "/").unwrap().unwrap(), 1)
}
#[test]
fn strict() {
    assert!(parse(r#"{"a":1,"a":2}"#).is_err());
    assert!(tokens("/~2").is_err());
    assert!(select(&parse("[0]").unwrap(), "/00").is_err());
    assert!(tokens("#/a").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.json");
    let o = d.path().join("report.json");
    std::fs::write(&p, r#"{"key":"private-value"}"#).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_jsonpathprobe"))
            .arg(&p)
            .args(["--pointer", "/key", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-value"));
}
#[test]
fn exact_large_number() {
    let v = parse(r#"{"n":123456789012345678901234567890}"#).unwrap();
    let r = probe(&v, "/n", true).unwrap();
    assert_eq!(
        r.value.unwrap().to_string(),
        "123456789012345678901234567890"
    )
}
#[test]
fn reserved_key_fails_closed() {
    assert!(parse(r#"{"$serde_json::private::Number":"123"}"#).is_err());
    assert!(parse(r#"{"\u0024serde_json::private::Number":"123"}"#).is_err());
}

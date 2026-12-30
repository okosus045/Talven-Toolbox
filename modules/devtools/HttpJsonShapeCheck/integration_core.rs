use httpjsonshapecheck::*;
#[test]
fn shape() {
    let v = parse(r#"{"ok":true,"items":[1],"private":"secret"}"#).unwrap();
    let e=parse_expect(r#"[{"pointer":"/ok","type":"boolean"},{"pointer":"/items/0","type":"string"},{"pointer":"/missing","type":"null","required":false},{"pointer":"/required","type":"string"}]"#).unwrap();
    let r = check(&v, &e).unwrap();
    assert_eq!(
        (
            r.matched,
            r.mismatched,
            r.optional_missing,
            r.required_missing
        ),
        (1, 1, 1, 1)
    );
    assert!(!r.valid);
    assert!(!serde_json::to_string(&r).unwrap().contains("secret"))
}
#[test]
fn strict() {
    assert!(parse(r#"{"x":1,"x":2}"#).is_err());
    assert!(
        parse_expect(r#"[{"pointer":"/a","type":"number"},{"pointer":"/a","type":"string"}]"#)
            .is_err()
    );
    assert!(parse_expect(r#"[{"pointer":"x","type":"number"}]"#).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("body.json");
    let e = d.path().join("expect.json");
    let o = d.path().join("r.json");
    std::fs::write(&p, r#"{"x":"private-text"}"#).unwrap();
    std::fs::write(&e, r#"[{"pointer":"/x","type":"string"}]"#).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_httpjsonshapecheck"))
            .arg(&p)
            .arg("--expect")
            .arg(&e)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-text"))
}

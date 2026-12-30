use apischemadiff::*;
const A: &str = r#"{"openapi":"3.1.0","paths":{"/private":{"get":{"responses":{"200":{}}}},"/removed":{"get":{}}}}"#;
const B: &str = r#"{"openapi":"3.1.0","paths":{"/private":{"get":{"responses":{"201":{}}}},"/new":{"post":{"requestBody":{"$ref":"https://example.test/never-fetch"}}}}}"#;
#[test]
fn diff() {
    let r = compare(&parse(A).unwrap(), &parse(B).unwrap(), true);
    assert_eq!(
        (r.added, r.removed, r.modified, r.responses_changed),
        (1, 1, 1, 1)
    );
    assert_eq!(r.details.unwrap().len(), 3);
    let r = compare(&parse(A).unwrap(), &parse(B).unwrap(), false);
    assert!(!serde_json::to_string(&r).unwrap().contains("/private"));
}
#[test]
fn strict() {
    assert!(parse(r#"{"openapi":"3.1.0","paths":{},"paths":{}}"#).is_err());
    assert!(parse(r#"{"openapi":"3.1.0","paths":{"/x":{"get":"bad"}}}"#).is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("old.json");
    let b = d.path().join("new.json");
    let o = d.path().join("diff.json");
    std::fs::write(&a, A).unwrap();
    std::fs::write(&b, B).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_apischemadiff"))
            .arg(&a)
            .arg(&b)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
}

use testreportcompare::*;
const A: &str = r#"<testsuite name="s"><testcase name="a"/><testcase name="b"><failure>private detail</failure></testcase><testcase name="removed"/></testsuite>"#;
const B: &str = r#"<testsuite name="s"><testcase name="a"><error/></testcase><testcase name="b"/><testcase name="new"><skipped/></testcase></testsuite>"#;
#[test]
fn changes() {
    let r = compare(&parse(A).unwrap(), &parse(B).unwrap(), true);
    assert_eq!(
        (
            r.added,
            r.removed,
            r.changed,
            r.pass_to_nonpass,
            r.nonpass_to_pass
        ),
        (1, 1, 2, 1, 1)
    );
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("private detail"));
}
#[test]
fn refuse() {
    assert!(
        parse(r#"<!DOCTYPE foo [<!ENTITY x SYSTEM "file:///etc/passwd">]><testsuite/>"#).is_err()
    );
    assert!(parse("<testsuite><testcase name='a'/><testcase name='a'/></testsuite>").is_err());
    assert!(parse("<testsuite><testcase/></testsuite>").is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.xml");
    let b = d.path().join("b.xml");
    let o = d.path().join("r.json");
    std::fs::write(&a, A).unwrap();
    std::fs::write(&b, B).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_testreportcompare"))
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

use markdownfrontmatterlint::*;
#[test]
fn valid() {
    let r=lint("---\ntitle: Example\ndate: 2024-02-29\ndraft: false\ntags: [\"a\",\"b\"]\n---\nbody secret",&["title".into()]).unwrap();
    assert!(r.valid);
    assert_eq!(r.key_count, 4)
}
#[test]
fn errors() {
    let r = lint(
        "---\ntitle: 4\ndate: 2023-02-29\na: !danger secret\na: another\n---",
        &["missing".into()],
    )
    .unwrap();
    assert_eq!(r.issues.len(), 5);
    assert!(!serde_json::to_string(&r).unwrap().contains("danger secret"));
    assert!(!lint("---\ntitle: x", &[]).unwrap().valid)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.md");
    let o = d.path().join("r.json");
    std::fs::write(&p, "---\ntitle: private-title\n---").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownfrontmatterlint"))
            .arg(&p)
            .args(["--require", "title", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-title"));
}

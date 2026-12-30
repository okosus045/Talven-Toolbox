use markdownlistaudit::*;
#[test]
fn style() {
    let r = audit(
        "- first\n  - nested\n* different\n   - bad indent\n\t+ tab\n\n1. one\n3. three\n",
        2,
        "-",
        true,
    )
    .unwrap();
    assert_eq!(r.list_items, 7);
    assert!(r.issues.iter().any(|i| i.code == "mixed-marker-at-level"));
    assert!(r
        .issues
        .iter()
        .any(|i| i.code == "indent-not-step-multiple"));
    assert!(r.issues.iter().any(|i| i.code == "ordered-sequence-gap"));
}
#[test]
fn fence() {
    let r = audit("```\n- fake\n```\n1. real\n1. also\n", 2, "any", false).unwrap();
    assert_eq!(r.list_items, 2);
    assert!(r.issues.is_empty());
    assert!(audit("- hi", 0, "any", false).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("list.md");
    let o = d.path().join("r.json");
    std::fs::write(&p, "- private-text\n* other").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownlistaudit"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-text"))
}

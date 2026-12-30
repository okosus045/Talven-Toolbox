use markdowntablecolumncheck::*;
#[test]
fn tables() {
    let r = check("| A | B |\n| --- | :---: |\n| secret text | `a|b` |\n| x |\n| x | y | z |\n")
        .unwrap();
    assert_eq!(r.tables.len(), 1);
    assert_eq!(r.tables[0].data_rows, 3);
    assert_eq!(r.issues.len(), 2);
    assert!(!serde_json::to_string(&r).unwrap().contains("secret text"))
}
#[test]
fn separator_and_fence() {
    let r = check("a | b | c\n--- | ---\nx | y | z\n\n```\na | b\n--- | ---\n```").unwrap();
    assert_eq!(r.tables.len(), 1);
    assert_eq!(r.issues[0].code, "separator-width");
    assert_eq!(
        check("a | b\n--- | ---\nfoo\\|bar | baz")
            .unwrap()
            .issues
            .len(),
        0
    )
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.md");
    let o = d.path().join("r.json");
    std::fs::write(&p, "a|b\n---|---\nprivate|x\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdowntablecolumncheck"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private"))
}

use markdownfootnotecheck::*;
#[test]
fn footnotes() {
    let s="Use [^A] and [^missing].\n[^a]: private body\n[^A]: duplicate\n[^unused]: unused\n```\n[^ignored]\n```\n`[^inline]` and \\[^escaped]";
    let r = check(s).unwrap();
    assert_eq!(r.reference_count, 2);
    assert_eq!(r.definition_count, 3);
    assert_eq!(r.missing["missing"], vec![1]);
    assert_eq!(r.duplicate_definitions["a"], vec![2, 3]);
    assert!(r.unused.contains_key("unused"));
    assert!(!serde_json::to_string(&r).unwrap().contains("private body"))
}
#[test]
fn unicode() {
    let r = check("[^Straße]\n[^STRASSE]: text").unwrap();
    assert!(r.missing.is_empty());
    assert!(r.unused.is_empty())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.md");
    let o = d.path().join("report.json");
    std::fs::write(&p, "[^a]\n[^a]: private-body").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownfootnotecheck"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-body"))
}

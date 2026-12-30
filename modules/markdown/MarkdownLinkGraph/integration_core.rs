use markdownlinkgraph::*;
#[test]
fn graph() {
    let d = tempfile::tempdir().unwrap();
    std::fs::write(d.path().join("a.md"),"[B](b.md)\n[missing](x.md)\n[web](https://example.test?secret=1)\n```\n[no](no.md)\n```\n![image](foo.md)\n[escape](../other.md)").unwrap();
    std::fs::write(d.path().join("b.md"), "[A](a.md)").unwrap();
    let g = analyze(d.path(), false, &|| false).unwrap();
    assert_eq!(g.nodes.len(), 2);
    assert_eq!(g.edges.len(), 5);
    assert!(g.edges.iter().any(|e| e.kind == "outside-or-invalid"));
    assert!(g.edges.iter().any(|e| e.kind == "missing-or-excluded"));
    assert!(!serde_json::to_string(&g).unwrap().contains("secret=1"));
}
#[test]
fn folder_and_cancel() {
    let d = tempfile::tempdir().unwrap();
    std::fs::create_dir(d.path().join("nested")).unwrap();
    std::fs::write(d.path().join("nested/b.md"), "hello").unwrap();
    assert_eq!(analyze(d.path(), false, &|| false).unwrap().nodes.len(), 0);
    assert_eq!(analyze(d.path(), true, &|| false).unwrap().nodes.len(), 1);
    assert!(analyze(d.path(), true, &|| true).is_err());
}
#[test]
fn cli_new_only() {
    let d = tempfile::tempdir().unwrap();
    std::fs::write(d.path().join("a.md"), "[b](b.md)").unwrap();
    let p = d.path().join("out.json");
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownlinkgraph"))
            .arg(d.path())
            .arg("--output")
            .arg(&p)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let j: serde_json::Value = serde_json::from_slice(&std::fs::read(p).unwrap()).unwrap();
    assert_eq!(j["edges"][0]["kind"], "missing-or-excluded");
}

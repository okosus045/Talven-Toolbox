use rustfeaturematrix::*;
const S:&str="[dependencies]\nfoo={version='1',optional=true}\nbar={version='1',optional=true}\n[features]\ndefault=['a','foo','dep:bar']\na=['b']\nb=['a','bar?/feature','missing']\n";
#[test]
fn graph() {
    let g = parse(S).unwrap();
    assert_eq!(g.implicit_optional_features, vec!["foo"]);
    assert_eq!(g.unresolved_plain_edges, 1);
    assert!(!g.cycles.is_empty());
    assert_eq!(
        closure(&g, "default").unwrap(),
        vec!["a", "b", "default", "foo"]
    )
}
#[test]
fn strict() {
    assert!(parse("[features]\na=1").is_err());
    assert!(parse("[features]\na=[]\na=[]").is_err());
    assert!(closure(&parse(S).unwrap(), "unknown").is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("Cargo.toml");
    let o = d.path().join("report.json");
    std::fs::write(&p, S).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_rustfeaturematrix"))
            .arg(&p)
            .args(["--feature", "default", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
}

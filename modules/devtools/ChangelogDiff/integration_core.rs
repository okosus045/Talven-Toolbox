use changelogdiff::*;
const S: &str = "## [2.0] - date\n### Added\n- b\n- c\n## [1.0]\n### Added\n- a\n- b\n";
#[test]
fn diff() {
    let v = parse(S).unwrap();
    let r = compare(&v, "1.0", "2.0", true).unwrap();
    assert_eq!(
        (r.added_count, r.removed_count, r.unchanged_count),
        (1, 1, 1)
    );
    assert_eq!(r.added, vec!["Added: c"]);
    assert!(compare(&v, "1.0", "2.0", false).unwrap().added.is_empty())
}
#[test]
fn duplicate_heading() {
    assert!(parse("## [1]\n## [1]").is_err());
    assert!(compare(&parse(S).unwrap(), "1.0", "1.0", true).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("CHANGELOG.md");
    let o = d.path().join("out.json");
    std::fs::write(&p, S).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_changelogdiff"))
            .arg(&p)
            .args(["--old", "1.0", "--new", "2.0", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
}

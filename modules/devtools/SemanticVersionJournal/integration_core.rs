use semanticversionjournal::*;
#[test]
fn bump() {
    let a = parse_change("fix=Correct bug").unwrap();
    let b = parse_change("feature=Add tool").unwrap();
    let c = parse_change("breaking=Remove API").unwrap();
    assert_eq!(propose("1.2.3", &[a.clone()]).unwrap().proposed, "1.2.4");
    assert_eq!(propose("1.2.3", &[a, b]).unwrap().proposed, "1.3.0");
    assert_eq!(propose("0.3.2", &[c]).unwrap().proposed, "1.0.0");
    assert_eq!(propose("1.2.3", &[]).unwrap().bump, "none")
}
#[test]
fn invalid() {
    assert!(propose("1.2.3-beta", &[]).is_err());
    assert!(parse_change("unknown=bad").is_err());
    assert!(parse_change("fix=foo\nbar").is_err());
    assert!(propose(
        "18446744073709551615.0.0",
        &[parse_change("breaking=x").unwrap()]
    )
    .is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let o = d.path().join("notes.md");
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_semanticversionjournal"))
            .args(["1.2.3", "--change", "fix=Correct bug", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(std::fs::read_to_string(o).unwrap().contains("1.2.4"))
}

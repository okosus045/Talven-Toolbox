use envvartemplatecheck::*;
#[test]
fn no_values() {
    let r = compare(
        parse("export TOKEN=\nMISSING=\n").unwrap(),
        parse("TOKEN=secret-value\nTOKEN=another-secret\nEXTRA='private=1'\n").unwrap(),
    );
    assert_eq!(r.missing, vec!["MISSING"]);
    assert_eq!(r.extra, vec!["EXTRA"]);
    assert_eq!(r.actual_duplicates["TOKEN"], vec![1, 2]);
    let s = serde_json::to_string(&r).unwrap();
    for v in ["secret-value", "another-secret", "private=1"] {
        assert!(!s.contains(v))
    }
}
#[test]
fn multiline_refuse() {
    assert!(parse("SECRET=\"line one\nOTHER=secret\n\"").is_err());
    assert!(parse("TOKEN=abc\\\nOTHER=val").is_err());
    assert!(parse("A=\"one\\\"two\" #comment").is_ok());
}
#[test]
fn malformed_safe() {
    let r = parse("bad key=secret\nnot-assignment-private").unwrap();
    assert_eq!(r.malformed_lines, vec![1, 2]);
    assert!(r.keys.is_empty())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join(".env.example");
    let b = d.path().join(".env");
    let o = d.path().join("report.json");
    std::fs::write(&a, "KEY=\n").unwrap();
    std::fs::write(&b, "KEY=private-token\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_envvartemplatecheck"))
            .arg(&a)
            .arg(&b)
            .args(["--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-token"));
}
#[test]
fn ambiguous_quote_refuses() {
    assert!(parse("KEY=before\"open\nPRIVATE_FRAGMENT=secret\n\"").is_err());
    assert!(parse("bad \"open\nPRIVATE_FRAGMENT=secret").is_err());
}

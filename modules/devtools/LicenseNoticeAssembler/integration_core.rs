use licensenoticeassembler::*;
#[test]
fn preservation() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("text.txt");
    std::fs::write(&p, "first\r\nsecond\n").unwrap();
    let s = Snippet {
        label: "Provided sample".into(),
        path: p.clone(),
    };
    let r = assemble(&[s.clone()], "Notices").unwrap();
    assert!(r.contains("first\r\nsecond\n"));
    assert!(!r.contains(p.to_str().unwrap()));
    assert!(assemble(&[s.clone(), s], "Notices").is_err())
}
#[test]
fn invalid() {
    assert!(parse_spec("bad").is_err());
    assert!(parse_spec("bad\nname=path").is_err());
    assert!(assemble(&[], "Notices").is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("source.txt");
    let out = d.path().join("notice.txt");
    std::fs::write(&p, "Fictional example notice").unwrap();
    let spec = format!("Example={}", p.display());
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_licensenoticeassembler"))
            .args(["--snippet", &spec, "--output"])
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(std::fs::read_to_string(out)
        .unwrap()
        .contains("Fictional example notice"));
    assert_eq!(
        std::fs::read_to_string(p).unwrap(),
        "Fictional example notice"
    )
}

use texttokencounter::*;
#[test]
fn sample() {
    let r = analyze(
        r#"Hi мир

é"#,
        "",
    )
    .unwrap();
    assert_eq!(r["unicode_words"], 3);
    assert_eq!(r["lines"], 3);
    assert_eq!(r["nonblank_lines"], 2);
    assert_eq!(r["grapheme_clusters"], 9);
}
#[test]
fn edge() {
    assert_eq!(analyze("a\n", "").unwrap()["lines"], 1);
    assert_eq!(analyze("", "").unwrap()["lines"], 0);
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let f = d.path().join("input.txt");
    let o = d.path().join("report.json");
    std::fs::write(
        &f,
        r#"Hi мир

é"#,
    )
    .unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_texttokencounter"))
            .arg(&f)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    let x = run();
    assert!(
        x.status.success(),
        "{:?}",
        String::from_utf8_lossy(&x.stderr)
    );
    let b = std::fs::read(&o).unwrap();
    assert!(serde_json::from_slice::<serde_json::Value>(&b).is_ok());
    assert!(!run().status.success());
    assert_eq!(std::fs::read(&o).unwrap(), b);
}

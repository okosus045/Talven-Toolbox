use unicodehealth::*;
#[test]
fn categories() {
    let r = analyze("a\u{202e}b\n\u{200b}\u{00a0}\u{0301}\u{0000}").unwrap();
    assert_eq!(r.counts["bidi-control"], 1);
    assert_eq!(r.counts["format-control"], 1);
    assert_eq!(r.counts["nonstandard-whitespace"], 1);
    assert_eq!(r.counts["combining-mark"], 1);
    assert_eq!(r.counts["control"], 1);
    assert_eq!(r.findings[0].line, 1);
    assert_eq!(r.findings[0].column, 2);
    assert_eq!(r.findings[0].byte_offset, 1);
    assert_eq!(r.findings[1].line, 2)
}
#[test]
fn normalization() {
    let a = "Cafe\u{0301}";
    let r = analyze(a).unwrap();
    assert!(!r.nfc);
    assert!(r.nfd);
    assert_eq!(normalize(a, "nfc").unwrap(), "Café");
    assert_eq!(normalize("①", "nfkc").unwrap(), "1");
    assert!(normalize(a, "bad").is_err())
}
#[test]
fn truncated_private() {
    let s = format!("private-value{}", "\u{200b}".repeat(10001));
    let r = analyze(&s).unwrap();
    assert!(r.truncated);
    assert_eq!(r.findings.len(), 10000);
    assert_eq!(r.counts["format-control"], 10001);
    assert!(!serde_json::to_string(&r).unwrap().contains("private-value"))
}
#[test]
fn cli_new_only() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("source.txt");
    let out = d.path().join("new.txt");
    std::fs::write(&p, "e\u{0301}").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_unicodehealth"))
            .arg(&p)
            .args(["--normalize", "nfc", "--output"])
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert_eq!(std::fs::read_to_string(out).unwrap(), "é");
    assert_eq!(std::fs::read_to_string(p).unwrap(), "e\u{0301}")
}

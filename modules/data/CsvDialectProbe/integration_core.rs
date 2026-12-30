use csvdialectprobe::*;
#[test]
fn quoted() {
    let r = probe("a,b\r\n1,\"x\ny\"\r\n2,z\n", true).unwrap();
    let c = &r.candidates[0];
    assert_eq!(c.logical_records, 3);
    assert_eq!(c.quoted_line_breaks, 1);
    assert_eq!((c.crlf, c.lf), (2, 1));
    assert_eq!(c.quote_errors, 0);
    assert_eq!(r.unique_consistent_multicolumn, Some("comma"))
}
#[test]
fn ambiguity() {
    let r = probe("a,b;c\n1,2;3\n", true).unwrap();
    assert!(r.unique_consistent_multicolumn.is_none());
    let r = probe("a,b\n1,\"oops", true).unwrap();
    assert!(r.candidates[0].quote_errors > 0);
}
#[test]
fn literal() {
    let r = probe("a;b\n1;\"broken", false).unwrap();
    assert_eq!(r.unique_consistent_multicolumn, Some("semicolon"))
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.csv");
    let o = d.path().join("r.json");
    std::fs::write(&p, "a,b\n1,private-value\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvdialectprobe"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-value"));
}

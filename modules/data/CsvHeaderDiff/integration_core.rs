use csvheaderdiff::*;
#[test]
fn headers() {
    let a = parse_text("a,b,b,\"x\ny\"\nprivate", "comma").unwrap();
    assert_eq!(a, vec!["a", "b", "b", "x\ny"]);
    let b = parse_text("b;a;c;\"x\ny\"", "semicolon").unwrap();
    let r = compare(&a, &b);
    assert_eq!(r.removed_occurrences["b"], 1);
    assert_eq!(r.added_occurrences["c"], 1);
    assert_eq!(r.old_duplicates["b"], vec![2, 3]);
    assert!(!r.common_unique_order_changed);
}
#[test]
fn reordered() {
    let r = compare(
        &parse_text("a,b,c", "comma").unwrap(),
        &parse_text("c,a,b", "comma").unwrap(),
    );
    assert!(r.common_unique_order_changed);
    assert_eq!(r.common_unique_position_changes.len(), 3);
    assert!(parse_text("\"unclosed", "comma").is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.csv");
    let b = d.path().join("b.csv");
    let o = d.path().join("r.json");
    std::fs::write(&a, "a,b\nprivate-value").unwrap();
    std::fs::write(&b, "b,a\nprivate-value").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvheaderdiff"))
            .arg(&a)
            .arg(&b)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-value"))
}

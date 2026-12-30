use configplaceholderaudit::*;
#[test]
fn counts() {
    let k = parse_names("A\nA\nUNUSED\n").unwrap();
    let r = audit("${A} {{A}} ${MISSING}\n${BAD-NAME}\n{{unclosed", &k).unwrap();
    assert_eq!(r.missing, vec!["MISSING"]);
    assert_eq!(r.unused, vec!["UNUSED"]);
    assert_eq!(r.repeated["A"], 2);
    assert_eq!(r.key_duplicate_lines, 1);
    assert_eq!(r.malformed_lines, vec![2, 3]);
}
#[test]
fn values_refused() {
    let e = parse_names("KEY=private-secret").unwrap_err();
    assert!(!e.to_string().contains("private-secret"));
    let r = audit("${BAD:private-secret}", &parse_names("").unwrap()).unwrap();
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("private-secret"))
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("template");
    let b = d.path().join("keys");
    let o = d.path().join("r.json");
    std::fs::write(&a, "value=${KEY}").unwrap();
    std::fs::write(&b, "KEY\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_configplaceholderaudit"))
            .arg(&a)
            .arg(&b)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
}

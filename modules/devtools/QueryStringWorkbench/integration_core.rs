use querystringworkbench::*;
#[test]
fn ordered() {
    let p = parse("?a=1&a=2&flag&empty=&x=%C3%A9+z", true).unwrap();
    assert_eq!(p[0].key, "a");
    assert_eq!(p[2].value, None);
    assert_eq!(p[3].value, Some(String::new()));
    assert_eq!(p[4].value.as_deref(), Some("é z"));
    assert_eq!(parse(&encode(&p, true).unwrap(), true).unwrap(), p);
    assert_eq!(report(&p, false).duplicate_key_count, 1);
}
#[test]
fn errors() {
    for s in ["x=%", "x=%ZZ", "x=%FF", "x=a#b"] {
        assert!(parse(s, false).is_err())
    }
    assert_eq!(
        parse("x=a+b", false).unwrap()[0].value.as_deref(),
        Some("a+b")
    )
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let o = d.path().join("q.txt");
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_querystringworkbench"))
            .args(["a=private-token&a=2", "--json", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    let r = run();
    assert!(r.status.success());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("private-token"));
    assert!(!run().status.success());
    assert_eq!(std::fs::read_to_string(o).unwrap(), "a=private-token&a=2")
}
#[test]
fn full_url_refused() {
    assert!(parse("https://example.test/?x=1", false).is_err());
}

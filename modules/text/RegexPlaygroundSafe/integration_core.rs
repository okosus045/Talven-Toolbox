use regexplaygroundsafe::*;
#[test]
fn captures() {
    let r = search("(a)(b)?", "éa\nab", false, false, 10, &|| false).unwrap();
    assert_eq!(r.match_count, 2);
    assert_eq!((r.hits[0].start, r.hits[0].column), (2, 2));
    assert_eq!(r.hits[0].groups[1], None);
    assert_eq!(r.hits[1].line, 2);
    assert!(r.complete)
}
#[test]
fn bounds() {
    assert!(
        !search("a", "aaaa", false, false, 2, &|| false)
            .unwrap()
            .complete
    );
    assert!(search("(?=a)", "a", false, false, 2, &|| false).is_err());
    assert!(search("a", "a", false, false, 2, &|| true).is_err());
    assert!(search("a", &"a".repeat(262145), false, false, 10, &|| false).is_err())
}
#[test]
fn flags() {
    assert_eq!(
        search("^abc", "x\nABC", true, true, 10, &|| false)
            .unwrap()
            .match_count,
        1
    );
    assert_eq!(
        search("^", "x", false, false, 10, &|| false).unwrap().hits[0].end,
        0
    )
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("source.txt");
    let out = d.path().join("report.json");
    std::fs::write(&p, "private-token").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_regexplaygroundsafe"))
            .arg(&p)
            .args(["--pattern", "token", "--output"])
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(out).unwrap().contains("token"));
}

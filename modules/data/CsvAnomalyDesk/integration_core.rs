use csvanomalydesk::*;
#[test]
fn counts() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.csv");
    std::fs::write(&p, "name,value\na,1\na,1\nb,2\nc,3\nd,1000\n,\n").unwrap();
    let t = table::load(&p, "comma", "auto").unwrap();
    let r = analyze(&t, 1.5, false).unwrap();
    assert_eq!(r.duplicate_rows, 1);
    assert_eq!(r.blank_cells, 2);
    assert_eq!(r.profiles[1].outliers, Some(1));
    assert!(r.profiles[1].numeric_summary.is_none());
    assert!(analyze(&t, 1.5, true).unwrap().profiles[1]
        .numeric_summary
        .is_some());
}
#[test]
fn mixed_and_order() {
    let t = table::Table {
        headers: vec!["x".into()],
        rows: vec![vec!["1".into()], vec!["NaN".into()], vec!["x".into()]],
        delimiter: "comma".into(),
        encoding: "utf-8".into(),
    };
    let r = analyze(&t, 1.5, false).unwrap();
    assert_eq!(r.profiles[0].non_numeric_count, 2);
    assert!(r.profiles[0].outliers.is_none());
    assert!(analyze(&t, 0., false).is_err());
}
#[test]
fn cli_new_only() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.csv");
    let out = d.path().join("out.json");
    std::fs::write(&p, "a,b\n1,2\n1,2\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvanomalydesk"))
            .arg(&p)
            .args(["--delimiter", "comma", "--output"])
            .arg(&out)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let j: serde_json::Value = serde_json::from_slice(&std::fs::read(out).unwrap()).unwrap();
    assert_eq!(j["duplicate_rows"], 1);
}
#[test]
fn strict_csv() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.csv");
    std::fs::write(&p, "a,b;c\n1,2;3\n").unwrap();
    assert!(table::load(&p, "auto", "auto").is_err());
}

use dataunitaudit::*;
#[test]
fn counts() {
    let t = table::Table {
        headers: ["value", "unit"].map(String::from).to_vec(),
        rows: [["1", "m"], ["2", "M"], ["NaN", "m"], ["", ""], ["3", "cm"]]
            .map(|r| r.map(String::from).to_vec())
            .to_vec(),
        delimiter: "comma".into(),
        encoding: "utf8".into(),
    };
    let r = audit(&t, "value", "unit", "m", true).unwrap();
    assert_eq!(
        (r.valid_numeric, r.invalid_numeric, r.missing_numeric),
        (3, 1, 1)
    );
    assert_eq!(
        (
            r.expected_unit_rows,
            r.unexpected_unit_rows,
            r.missing_unit_rows
        ),
        (2, 2, 1)
    );
    assert_eq!(r.numeric_and_expected_rows, 1);
    assert!(r.mixed_units);
    assert_eq!(r.label_profiles.unwrap().len(), 4);
    assert!(audit(&t, "value", "unit", "m", false)
        .unwrap()
        .label_profiles
        .is_none())
}
#[test]
fn bad() {
    let t = table::Table {
        headers: vec!["x".into()],
        rows: vec![],
        delimiter: "comma".into(),
        encoding: "utf8".into(),
    };
    assert!(audit(&t, "x", "x", "m", false).is_err());
    assert!(audit(&t, "x", "y", "", false).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("measure.csv");
    let o = d.path().join("r.json");
    std::fs::write(&p, "value,unit\n10,secret-label\n20,m\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_dataunitaudit"))
            .arg(&p)
            .args(["--expected-unit", "m", "--delimiter", "comma", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("secret-label"));
}

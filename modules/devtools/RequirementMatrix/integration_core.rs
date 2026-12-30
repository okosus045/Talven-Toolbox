use requirementmatrix::*;
#[test]
fn mapping() {
    let t = table::Table {
        headers: ["requirement", "test", "status"].map(String::from).to_vec(),
        rows: [
            ["r1", "t1", "pass"],
            ["r1", "t1", "fail"],
            ["r2", "t2", "PASS"],
            ["r3", "", "pending"],
            ["", "t4", "pass"],
            ["r4", "t5", "?"],
        ]
        .map(|r| r.map(String::from).to_vec())
        .to_vec(),
        delimiter: "comma".into(),
        encoding: "utf8".into(),
    };
    let r = analyze(&t, "requirement", "test", "status", true).unwrap();
    assert_eq!(r.requirements, 4);
    assert_eq!(r.conflicting_mappings, 1);
    assert_eq!(r.fully_passed_requirements, 1);
    assert_eq!(r.unmapped_requirements, 1);
    assert_eq!(r.unknown_status_rows, 1);
    assert_eq!(r.missing_requirement_rows, 1);
    assert!(analyze(&t, "requirement", "test", "status", false)
        .unwrap()
        .details
        .is_none())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("matrix.csv");
    let o = d.path().join("report.json");
    std::fs::write(&p, "requirement,test,status\nR1,T1,pass\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_requirementmatrix"))
            .arg(&p)
            .args(["--delimiter", "comma", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("R1"))
}

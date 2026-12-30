use jsonarrayprofiler::*;
#[test]
fn counts() {
    let v = parse(r#"[{"a":1,"b":null},{"a":"x"},{"b":null},3,[]]"#).unwrap();
    let r = profile(&v, true).unwrap();
    assert_eq!(
        (
            r.rows,
            r.object_rows,
            r.distinct_fields,
            r.mixed_type_fields,
            r.total_missing_field_occurrences
        ),
        (5, 3, 2, 1, 2)
    );
    let f = r.fields.unwrap();
    assert_eq!(f[1].types["null"], 2);
    assert_eq!(f[1].missing_in_objects, 1)
}
#[test]
fn strict() {
    assert!(parse(r#"[{"a":1,"a":2}]"#).is_err());
    assert!(profile(&parse("{}").unwrap(), false).is_err());
    assert_eq!(
        profile(&parse("[123456789012345678901234567890]").unwrap(), false)
            .unwrap()
            .element_types["number"],
        1
    )
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.json");
    let o = d.path().join("report.json");
    std::fs::write(&p, r#"[{"private-field":"private-value"}]"#).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_jsonarrayprofiler"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let s = std::fs::read_to_string(o).unwrap();
    assert!(!s.contains("private-field"));
    assert!(!s.contains("private-value"))
}

use jsonenumcoverage::*;
#[test]
fn counts() {
    let r = cover(
        &parse(r#"{"enum":["private",1,true,null,"unused"]}"#).unwrap(),
        &parse(r#"["private",1.0,1e0,true,false,null,{},2]"#).unwrap(),
        false,
    )
    .unwrap();
    assert_eq!(
        (
            r.used_enum_count,
            r.unused_enum_count,
            r.matching_rows,
            r.nonmatching_scalar_rows,
            r.nonscalar_rows
        ),
        (4, 1, 5, 2, 1)
    );
    assert_eq!(r.entries[1].count, 2);
    assert!(!serde_json::to_string(&r).unwrap().contains("private"))
}
#[test]
fn duplicates() {
    assert!(cover(&parse("[1,1.0]").unwrap(), &parse("[]").unwrap(), false).is_err());
    assert!(cover(&parse("[-0,0]").unwrap(), &parse("[]").unwrap(), false).is_err());
    assert!(cover(&parse("[{}]").unwrap(), &parse("[]").unwrap(), false).is_err());
}
#[test]
fn exact() {
    let r = cover(
        &parse("[123456789012345678901234567890,1e100]").unwrap(),
        &parse("[123456789012345678901234567891,10e99]").unwrap(),
        false,
    )
    .unwrap();
    assert_eq!(r.matching_rows, 1);
    assert_eq!(r.entries[1].count, 1)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("data.json");
    let e = d.path().join("enum.json");
    let o = d.path().join("r.json");
    std::fs::write(&p, r#"["private"]"#).unwrap();
    std::fs::write(&e, r#"["private","other"]"#).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_jsonenumcoverage"))
            .arg(&p)
            .arg("--schema")
            .arg(&e)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private"));
}

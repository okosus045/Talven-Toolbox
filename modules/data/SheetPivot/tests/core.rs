use sheetpivot::*;
use std::fs;
fn fixture(text: &str) -> (tempfile::TempDir, std::path::PathBuf) {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("data.csv");
    fs::write(&p, text).unwrap();
    (d, p)
}
fn agg(text: &str, cols: &[&str], numeric: Option<&str>) -> Aggregates {
    let (_d, p) = fixture(text);
    let t = load(&p, "comma", "auto").unwrap();
    aggregate(
        &t,
        &cols.iter().map(|x| x.to_string()).collect::<Vec<_>>(),
        numeric,
    )
    .unwrap()
}
fn first(a: &Aggregates) -> serde_json::Value {
    group_record(&a.groups[0].0, &a.groups[0].1, a.report.numeric_selected)
}
#[test]
fn decimal() {
    let a = agg(
        "group,value\na,0.1\na,0.2\na,0.3\n",
        &["group"],
        Some("value"),
    );
    let v = first(&a);
    assert_eq!(v["sum"], "0.6");
    assert_eq!(v["min"], "0.1");
    assert_eq!(v["max"], "0.3");
    assert_eq!(v["mean_decimal"], "0.2");
}
#[test]
fn repeating_mean() {
    let a = agg("g,v\nx,0\nx,0\nx,1\n", &["g"], Some("v"));
    let v = first(&a);
    assert_eq!(v["mean_exact_numerator"], "1");
    assert_eq!(v["mean_exact_denominator"], 3);
    assert_eq!(v["mean_decimal"], "0.3333333333333333333333333333");
}
#[test]
fn large_exact() {
    let a = agg("g,v\nx,1e100\nx,1e-100\n", &["g"], Some("v"));
    let v = first(&a);
    let s = v["sum"].as_str().unwrap();
    assert!(s.starts_with(&format!("1{}.", "0".repeat(100))));
    assert!(s.ends_with(&format!("{}1", "0".repeat(99))));
}
#[test]
fn invalid_missing() {
    let a = agg(
        "g,v\nx,\nx,NaN\nx,not numeric\nx,2\nx,1e999\n",
        &["g"],
        Some("v"),
    );
    assert_eq!(
        (
            a.report.valid_numeric_rows,
            a.report.missing_numeric_rows,
            a.report.invalid_numeric_rows
        ),
        (1, 1, 3)
    );
}
#[test]
fn no_valid() {
    let a = agg("g,v\nx,none\n", &["g"], Some("v"));
    let v = first(&a);
    assert_eq!(v["sum"], "");
    assert_eq!(v["mean_decimal"], "");
}
#[test]
fn count_only() {
    let a = agg("g,v\nx,a\nx,b\n,1\n", &["g"], None);
    assert_eq!((a.report.groups, a.report.rows_with_blank_group), (2, 1));
    assert_eq!(first(&a)["count"], 2);
}
#[test]
fn composite() {
    let a = agg("g,k,v\nx,a,1\nx,b,2\nx,a,3\n", &["g", "k"], Some("v"));
    assert_eq!(a.report.groups, 2);
    assert_eq!(first(&a)["sum"], "4");
}
#[test]
fn duplicate_headers() {
    let (_d, p) = fixture("g,g\nx,y\n");
    assert!(load(&p, "comma", "auto").is_err());
}
#[test]
fn duplicate_selection() {
    let (_d, p) = fixture("g,v\nx,1\n");
    let t = load(&p, "comma", "auto").unwrap();
    assert!(aggregate(&t, &["g".into(), "g".into()], None).is_err());
    assert!(aggregate(&t, &["g".into()], Some("g")).is_err());
}
#[test]
fn ambiguous() {
    let(_d,p)=fixture("name;label,secret\nalice,\"PRIVATE_ONE;part1\nPRIVATE_TWO;part2\"\nbob,\"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4\"\n");
    assert!(load(&p, "auto", "auto").unwrap_err().contains("Ambiguous"));
    assert_eq!(load(&p, "comma", "auto").unwrap().rows.len(), 2);
}
#[test]
fn invalid_candidate() {
    let (_d, p) = fixture("id;label,id;label\na;c,b;d\n");
    assert!(load(&p, "auto", "auto").unwrap_err().contains("Ambiguous"));
    assert!(load(&p, "comma", "auto").unwrap_err().contains("duplicate"));
}
#[test]
fn multiline() {
    let a = agg("g,v\n\"x\ny\",1\n", &["g"], Some("v"));
    assert_eq!(a.groups[0].0[0], "x\ny");
}
#[test]
fn export_escape() {
    let a = agg("g,v\n=SUM(A1),-2\n\"  @x\",1\n", &["g"], Some("v"));
    let d = tempfile::tempdir().unwrap();
    let out = d.path().join("out.csv");
    export(&out, &["g".into()], &a).unwrap();
    let text = fs::read_to_string(&out).unwrap();
    assert!(text.contains("'=SUM(A1)"));
    assert!(text.contains("'  @x"));
    assert!(text.contains(",-2,"));
    assert!(export(&out, &["g".into()], &a).is_err());
}
#[test]
fn privacy() {
    let a = agg(
        "SECRET_HEADER,v\nPRIVATE_VALUE,123\n",
        &["SECRET_HEADER"],
        Some("v"),
    );
    let s = serde_json::to_string(&a.report).unwrap();
    assert!(!s.contains("PRIVATE"));
    assert!(!s.contains("SECRET"));
    assert!(!s.contains("123"));
}
#[test]
fn cli() {
    let (_d, p) = fixture("g,v\nPRIVATE,123\n");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_sheetpivot"))
        .args([p.to_str().unwrap(), "--group", "g", "--numeric", "v"])
        .output()
        .unwrap();
    assert!(out.status.success());
    assert!(!String::from_utf8_lossy(&out.stdout).contains("PRIVATE"));
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["groups"], 1);
}
#[test]
fn cancellation_arithmetic() {
    let a = agg("g,v\nx,1e100\nx,-1e100\nx,1e-100\n", &["g"], Some("v"));
    let v = first(&a);
    assert_eq!(v["sum"], format!("0.{}1", "0".repeat(99)));
}
#[test]
fn negative_mean() {
    let a = agg("g,v\nx,-1\nx,0\nx,0\n", &["g"], Some("v"));
    assert_eq!(first(&a)["mean_decimal"], "-0.3333333333333333333333333333");
}

#[test]
fn exact_mean_scale() {
    let a = agg("g,v\nx,0.10\nx,0.20\nx,0.30\n", &["g"], Some("v"));
    assert_eq!(first(&a)["mean_decimal"], "0.20");
}

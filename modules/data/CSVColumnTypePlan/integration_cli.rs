use csvcolumntypeplan::*;
use std::{fs, path::PathBuf, process::Command};
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
#[test]
fn type_distribution_privacy() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f,"private-header,amount,date,flag\n001,1,2024-02-29,true\n002,1.5,2024-03-01,false\n003,,2024-03-02,true").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvcolumntypeplan"))
        .arg(&f)
        .args(["--columns", "1,2,3,4"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private-header") && !s.contains("2024-02-29"));
    let r: serde_json::Value = serde_json::from_str(&s).unwrap();
    assert_eq!(r["columns"][0]["suggested"], "text_or_mixed_review");
    assert_eq!(
        r["columns"][1]["suggested"],
        "decimal_or_float_review_precision"
    );
    assert_eq!(r["columns"][2]["suggested"], "date");
    assert_eq!(r["columns"][3]["suggested"], "boolean");
}
#[test]
fn invalid_columns_and_report() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,b\n1,2").unwrap();
    assert!(inspect(&f, &[3], false).is_err());
    assert!(inspect(&f, &[1, 1], false).is_err());
    let r = inspect(&f, &[1], false).unwrap();
    let out = p.join("report");
    save(&out, &r).unwrap();
    assert!(save(&out, &r).is_err());
}

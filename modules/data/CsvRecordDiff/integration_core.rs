use csvrecorddiff::*;
fn t(head: &[&str], rows: &[&[&str]]) -> table::Table {
    table::Table {
        headers: head.iter().map(|s| s.to_string()).collect(),
        rows: rows
            .iter()
            .map(|r| r.iter().map(|s| s.to_string()).collect())
            .collect(),
        delimiter: "comma".into(),
        encoding: "utf8".into(),
    }
}
#[test]
fn transitions() {
    let a = t(
        &["id", "a", "b"],
        &[
            &["1", "", "old"],
            &["2", "value", "same"],
            &["3", "gone", "gone"],
            &["5", " ", "x"],
        ],
    );
    let b = t(
        &["b", "id", "a", "c"],
        &[
            &["new", "1", "filled", "extra"],
            &["same", "2", "", "extra"],
            &["new", "4", "new", "extra"],
            &["x", "5", "", "extra"],
        ],
    );
    let r = compare(&a, &b, "id", "id", true).unwrap();
    assert_eq!(
        (r.matched, r.old_only, r.new_only, r.changed_matched),
        (3, 1, 1, 3)
    );
    assert_eq!(
        (
            r.common_fields[0].blank_to_value,
            r.common_fields[0].value_to_blank,
            r.common_fields[0].blank_repr_changed
        ),
        (1, 1, 1)
    );
    assert_eq!(r.added_headers, vec!["c"]);
}
#[test]
fn duplicate() {
    let a = t(&["id"], &[&["secret"], &["secret"]]);
    assert!(!compare(&a, &a, "id", "id", false)
        .unwrap_err()
        .to_string()
        .contains("secret"));
    let a = t(&["id"], &[&[""]]);
    assert!(compare(&a, &a, "id", "id", false).is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.csv");
    let b = d.path().join("b.csv");
    let o = d.path().join("r.json");
    std::fs::write(&a, "id,x\nprivate-key,old-secret\n").unwrap();
    std::fs::write(&b, "id,x\nprivate-key,new-secret\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvrecorddiff"))
            .arg(&a)
            .arg(&b)
            .args(["--delimiter", "comma", "--output"])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let s = std::fs::read_to_string(o).unwrap();
    assert!(!s.contains("private-key"));
    assert!(!s.contains("new-secret"));
}

use markdownimagerefaudit::*;
#[test]
fn sample() {
    let r = analyze(
        r#"![alt](private)
![][x]
[x]: a
![z][missing]"#,
        "",
    )
    .unwrap();
    assert_eq!(r["images_recognized"], 3);
    assert_eq!(r["empty_alt_count"], 1);
    assert_eq!(r["details"][2]["missing_reference"], true);
    assert!(!r.to_string().contains("private"));
}
#[test]
fn edge() {
    assert_eq!(
        analyze("![](x)\n    ![](y)", "").unwrap()["images_recognized"],
        1
    );
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let f = d.path().join("input.txt");
    let o = d.path().join("report.json");
    std::fs::write(
        &f,
        r#"![alt](private)
![][x]
[x]: a
![z][missing]"#,
    )
    .unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownimagerefaudit"))
            .arg(&f)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    let x = run();
    assert!(
        x.status.success(),
        "{:?}",
        String::from_utf8_lossy(&x.stderr)
    );
    let b = std::fs::read(&o).unwrap();
    assert!(serde_json::from_slice::<serde_json::Value>(&b).is_ok());
    assert!(!run().status.success());
    assert_eq!(std::fs::read(&o).unwrap(), b);
}

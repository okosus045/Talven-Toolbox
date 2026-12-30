use semverrangelab::*;
#[test]
fn ranges() {
    let v = ["1.2.3", "1.9.0", "2.0.0", "1.3.0-beta.1", "bad"].map(String::from);
    let r = evaluate("^1.2", &v).unwrap();
    assert_eq!((r.matching, r.nonmatching, r.invalid), (2, 2, 1));
    assert!(evaluate("not a req", &v).is_err())
}
#[test]
fn samples() {
    assert_eq!(
        patch_samples("1.2.3", 3).unwrap(),
        vec!["1.2.3", "1.2.4", "1.2.5"]
    );
    assert!(patch_samples("1.2.3-beta", 2).is_err());
    assert!(patch_samples("1.2.18446744073709551615", 2).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let o = d.path().join("r.json");
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_semverrangelab"))
            .args([
                "^1.2",
                "--candidate",
                "1.8.0",
                "--candidate",
                "2.0.0",
                "--output",
            ])
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    let j: serde_json::Value = serde_json::from_slice(&std::fs::read(o).unwrap()).unwrap();
    assert_eq!(j["matching"], 1)
}

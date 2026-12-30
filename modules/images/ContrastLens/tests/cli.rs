#[test]
fn cli_json() {
    let o = std::process::Command::new(env!("CARGO_BIN_EXE_contrastlens"))
        .args(["check", "#777", "#fff", "--json"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let v: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(v["assessment"]["passes"]["AA normal"], false);
    assert_eq!(v["suggestions"]["alternatives"][0]["color"], "#767676");
}

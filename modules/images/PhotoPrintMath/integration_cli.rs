use photoprintmath::calculate;
#[test]
fn exact() {
    let r = calculate(1200, 1800, 101.6, 152.4, 300.).unwrap();
    assert!((r.effective_ppi[0] - 300.).abs() < 1e-8);
    assert_eq!(r.required_pixels, [1200, 1800]);
    assert!(r.aspect_difference_percent.abs() < 1e-8);
}
#[test]
fn invalid() {
    assert!(calculate(0, 200, 100., 100., 300.).is_err());
    assert!(calculate(100, 200, f64::NAN, 100., 300.).is_err());
}
#[test]
fn cli() {
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_photoprintmath"))
        .args(["1200", "1800", "--mm", "101.6", "152.4"])
        .output()
        .unwrap();
    assert!(r.status.success());
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(&r.stdout).unwrap()["required_pixels"],
        serde_json::json!([1200, 1800])
    );
}

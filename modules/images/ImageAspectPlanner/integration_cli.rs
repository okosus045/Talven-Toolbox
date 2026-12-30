use imageaspectplanner::plan;
#[test]
fn basic() {
    let p = plan(640, 480, 1920, 1080).unwrap();
    assert_eq!(p.contain, [1440, 1080]);
    assert_eq!(p.cover, [1920, 1440]);
    assert_eq!(p.pad, [240, 0, 240, 0]);
    assert_eq!(p.trim, [0, 180, 0, 180]);
    assert_eq!(p.integer_scale, Some(2));
}
#[test]
fn bounds() {
    assert!(plan(0, 1, 1, 1).is_err());
    assert!(plan(32769, 1, 1, 1).is_err());
    assert_eq!(plan(20000, 1, 1, 1).unwrap().contain, [1, 1]);
}
#[test]
fn many() {
    for w in 1..40 {
        for h in 1..40 {
            let p = plan(w, h, 19, 23).unwrap();
            assert!(
                p.contain[0] <= 19 && p.contain[1] <= 23 && p.cover[0] >= 19 && p.cover[1] >= 23
            );
        }
    }
}
#[test]
fn cli() {
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_imageaspectplanner"))
        .args(["640", "480", "1920", "1080"])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(&r.stdout).unwrap()["contain"],
        serde_json::json!([1440, 1080])
    );
}

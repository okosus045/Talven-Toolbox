use foldersizeforecast::*;
use std::process::Command;
#[test]
fn reserve_and_full() {
    let f = predict(100, 50, 20, 10, scenario("normal:10:0").unwrap()).unwrap();
    assert_eq!(f.first_below_reserve, Some(4));
    assert_eq!(f.first_full, Some(5));
    assert_eq!(f.days[6].shortfall_mib, 10);
}
#[test]
fn weekly_reclaim_and_capacity() {
    let f = predict(100, 10, 20, 8, scenario("cleanup:0:100").unwrap()).unwrap();
    assert_eq!(f.first_below_reserve, Some(0));
    assert_eq!(f.days[7].remaining_mib, 100);
}
#[test]
fn cli_multiple() {
    let o = Command::new(env!("CARGO_BIN_EXE_foldersizeforecast"))
        .args([
            "--capacity-mib",
            "100",
            "--free-mib",
            "50",
            "--reserve-mib",
            "10",
            "--days",
            "10",
            "--scenario",
            "fast:10:0",
            "--scenario",
            "slow:2:0",
        ])
        .output()
        .unwrap();
    assert!(o.status.success(), "{:?}", o);
    let r: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r[0]["first_full"], 5);
    assert!(r[1]["first_full"].is_null());
}
#[test]
fn invalid_bounds() {
    assert!(predict(100, 101, 20, 1, scenario("x:1:0").unwrap()).is_err());
    assert!(predict(100, 10, 20, 3651, scenario("x:1:0").unwrap()).is_err());
    assert!(scenario("x:-1:0").is_err());
}

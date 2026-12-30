use chrono::{NaiveDate, NaiveTime, TimeZone, Utc};
use timezonedesk::*;
fn targets(n: &str) -> Vec<String> {
    vec![n.into()]
}
fn c(src: &str, d: &str, t: &str, target: &str, choice: Option<&str>) -> serde_json::Value {
    convert(src, d, t, &targets(target), choice).unwrap()
}
fn o(src: &str, d: &str, rs: &[&str], week: bool, min: u32) -> serde_json::Value {
    let rules = rs
        .iter()
        .map(|x| parse_rule(x, week).unwrap())
        .collect::<Vec<_>>();
    overlap(src, d, &rules, min).unwrap()
}
#[test]
fn utc() {
    let r = c("UTC", "2026-01-05", "09:15", "UTC", None);
    assert_eq!(r["status"], "resolved");
    assert_eq!(r["selected"]["utc"], "2026-01-05T09:15:00+00:00")
}
#[test]
fn fractional() {
    assert_eq!(
        c("UTC", "2026-01-05", "12:00", "Asia/Kathmandu", None)["selected"]["zones"][1]["local"],
        "2026-01-05T17:45:00+05:45"
    )
}
#[test]
fn rollover() {
    assert_eq!(
        c("UTC", "2026-01-05", "20:00", "Asia/Tokyo", None)["selected"]["zones"][1]["local"],
        "2026-01-06T05:00:00+09:00"
    )
}
#[test]
fn gap() {
    let r = c("America/New_York", "2026-03-08", "02:30", "UTC", None);
    assert_eq!(r["status"], "nonexistent");
    assert!(r["selected"].is_null())
}
#[test]
fn fold() {
    let r = c("America/New_York", "2026-11-01", "01:30", "UTC", None);
    assert_eq!(r["status"], "ambiguous");
    assert_eq!(r["choices"][0]["utc"], "2026-11-01T05:30:00+00:00");
    assert_eq!(r["choices"][1]["utc"], "2026-11-01T06:30:00+00:00");
    assert!(r["selected"].is_null())
}
#[test]
fn fold_explicit() {
    assert_eq!(
        c(
            "America/New_York",
            "2026-11-01",
            "01:30",
            "UTC",
            Some("later")
        )["selected"]["utc"],
        "2026-11-01T06:30:00+00:00"
    )
}
#[test]
fn invalid_inputs() {
    for d in ["2026-02-30", "20260101", "1899-01-01"] {
        assert!(parse_date(d).is_err())
    }
    for t in ["24:00", "10:60", "9:00"] {
        assert!(parse_clock(t).is_err())
    }
    assert!(get_zone("Unknown/Zone").is_err());
    assert!(convert("UTC", "2026-01-01", "12:00", &[], None).is_err())
}
#[test]
fn standard_overlap() {
    let r = o(
        "UTC",
        "2026-01-05",
        &["Europe/London=09:00-17:00", "America/New_York=09:00-17:00"],
        false,
        30,
    );
    assert_eq!(r["coverage_complete"], true);
    assert_eq!(r["windows"][0]["minutes"].as_f64(), Some(180.0));
    assert_eq!(r["windows"][0]["utc_start"], "2026-01-05T14:00:00+00:00")
}
#[test]
fn seasonal() {
    let r = o(
        "UTC",
        "2026-03-15",
        &["Europe/London=09:00-17:00", "America/New_York=09:00-17:00"],
        false,
        30,
    );
    assert_eq!(r["windows"][0]["minutes"].as_f64(), Some(240.0))
}
#[test]
fn overnight() {
    let r = o("UTC", "2026-01-05", &["UTC=22:00-02:00"], false, 30);
    assert_eq!(r["windows"].as_array().unwrap().len(), 2);
    assert_eq!(r["windows"][0]["minutes"].as_f64(), Some(120.0));
    assert_eq!(r["windows"][1]["minutes"].as_f64(), Some(120.0))
}
#[test]
fn weekdays() {
    assert_eq!(
        o("UTC", "2026-01-05", &["UTC=09:00-17:00"], true, 30)["windows"]
            .as_array()
            .unwrap()
            .len(),
        1
    );
    assert!(
        o("UTC", "2026-01-03", &["UTC=09:00-17:00"], true, 30)["windows"]
            .as_array()
            .unwrap()
            .is_empty()
    )
}
#[test]
fn friday_overnight() {
    let r = o("UTC", "2026-01-03", &["UTC=22:00-02:00"], true, 30);
    assert_eq!(r["windows"].as_array().unwrap().len(), 1);
    assert_eq!(r["windows"][0]["minutes"].as_f64(), Some(120.0))
}
#[test]
fn minimum() {
    assert!(
        o("UTC", "2026-01-05", &["UTC=09:00-09:20"], false, 30)["windows"]
            .as_array()
            .unwrap()
            .is_empty()
    )
}
#[test]
fn duplicate_rules() {
    assert!(overlap(
        "UTC",
        "2026-01-05",
        &[
            parse_rule("UTC=09:00-17:00", false).unwrap(),
            parse_rule("UTC=10:00-15:00", false).unwrap()
        ],
        30
    )
    .is_err())
}
#[test]
fn bad_rules() {
    for s in ["UTC=09:00-09:00", "UTC=25:00-17:00", "bad"] {
        assert!(parse_rule(s, false).is_err())
    }
}
#[test]
fn gap_boundary() {
    let r = o(
        "America/New_York",
        "2026-03-08",
        &["America/New_York=02:30-04:00"],
        false,
        30,
    );
    assert_eq!(r["coverage_complete"], false);
    assert!(r["windows"].as_array().unwrap().is_empty())
}
#[test]
fn fold_boundary() {
    let r = o(
        "America/New_York",
        "2026-11-01",
        &["America/New_York=01:30-04:00"],
        false,
        30,
    );
    assert_eq!(r["coverage_complete"], false);
    assert!(r["windows"].as_array().unwrap().is_empty())
}
#[test]
fn missing_day() {
    let r = o(
        "Pacific/Apia",
        "2011-12-30",
        &["UTC=09:00-17:00"],
        false,
        30,
    );
    assert_eq!(r["coverage_complete"], false);
    assert!(r["utc_window"].is_null())
}
#[test]
fn short_day() {
    let r = o(
        "America/New_York",
        "2026-03-08",
        &["America/New_York=00:00-23:59"],
        false,
        30,
    );
    assert_eq!(r["windows"][0]["minutes"].as_f64(), Some(1379.0))
}
#[test]
fn intervals() {
    let a = Utc.with_ymd_and_hms(2024, 1, 1, 1, 0, 0).unwrap();
    let b = Utc.with_ymd_and_hms(2024, 1, 1, 2, 0, 0).unwrap();
    let c = Utc.with_ymd_and_hms(2024, 1, 1, 3, 0, 0).unwrap();
    assert!(intersect(&[(a, b)], &[(b, c)]).is_empty());
    assert_eq!(merged(vec![(a, b), (b, c)]), vec![(a, c)])
}
#[test]
fn historical_offset_seconds() {
    let d = NaiveDate::from_ymd_opt(1900, 1, 1)
        .unwrap()
        .and_time(NaiveTime::from_hms_opt(12, 0, 0).unwrap());
    let z = get_zone("Europe/Paris").unwrap();
    let u = resolve_local(d, z)[0];
    assert_eq!(iso(u.with_timezone(&z)), "1900-01-01T12:00:00+00:09:21")
}
struct Temp(std::path::PathBuf);
impl Temp {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "timezone-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir(&p).unwrap();
        Self(p)
    }
}
impl Drop for Temp {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
#[test]
fn cli_export() {
    let t = Temp::new();
    let p = t.0.join("plan.txt");
    let mut args = vec![
        "convert",
        "--source",
        "UTC",
        "--date",
        "2026-01-05",
        "--time",
        "12:00",
        "--zone",
        "UTC",
        "--output",
    ];
    args.push(p.to_str().unwrap());
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_timezonedesk"))
            .args(&args)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    let previous = std::fs::read(&p).unwrap();
    assert_eq!(run().status.code(), Some(2));
    assert_eq!(previous, std::fs::read(p).unwrap());
}
#[test]
fn cli_overlap() {
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_timezonedesk"))
        .args([
            "overlap",
            "--source",
            "UTC",
            "--date",
            "2026-01-05",
            "--work",
            "UTC=09:00-10:00",
        ])
        .output()
        .unwrap();
    assert!(r.status.success());
    assert!(String::from_utf8_lossy(&r.stdout).contains("60 minutes"))
}

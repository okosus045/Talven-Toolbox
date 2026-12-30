use chrono::{Datelike, Duration, NaiveDate, Timelike};
use crondesk::*;
use serde_json::Value;
fn c(s: &str) -> Cron {
    parse_cron(s).unwrap()
}
fn find(exp: &str, zone: &str, start: &str, count: usize, horizon: i64, inclusive: bool) -> Value {
    let z = load_zone(zone).unwrap();
    let s = parse_start(start, z, None).unwrap();
    find_next(
        &c(exp),
        z,
        s,
        count,
        horizon,
        inclusive,
        || false,
        |_, _| {},
    )
    .unwrap()
}
#[test]
fn numeric_fields() {
    let c = c("*/15 8-18/2 1,15 JAN,MAR MON-FRI");
    assert_eq!(c.fields[0].values, vec![0, 15, 30, 45]);
    assert_eq!(c.fields[1].values, vec![8, 10, 12, 14, 16, 18]);
    assert_eq!(c.fields[2].values, vec![1, 15]);
    assert_eq!(c.fields[3].values, vec![1, 3]);
    assert_eq!(c.fields[4].values, vec![1, 2, 3, 4, 5]);
}
#[test]
fn sun() {
    for exp in ["0 0 * * 0", "0 0 * * 7", "0 0 * * sun", "0 0 * * 0,7"] {
        assert_eq!(c(exp).fields[4].values, vec![0]);
    }
}
#[test]
fn invalid() {
    for s in [
        "@daily",
        "0 0 * * * command",
        "0 0 0 * * *",
        "60 0 * * *",
        "0 24 * * *",
        "0 0 0 * *",
        "0 0 * 13 *",
        "0 0 * * 8",
        "*/0 0 * * *",
        "1/2 0 * * *",
        "5-2 0 * * *",
        "0 0 L * *",
        "0 0 * * MON-SUN",
        "0 0 * * ?",
        "0 0 * * MON#1",
        "0, 0 * * *",
        "*,1 0 * * *",
    ] {
        assert!(parse_cron(s).is_err(), "{s}");
    }
}
fn d(y: i32, m: u32, d: u32) -> NaiveDate {
    NaiveDate::from_ymd_opt(y, m, d).unwrap()
}
#[test]
fn dom_dow_or() {
    let c = c("0 9 15 * MON");
    assert_eq!(c.day_rule(), "or_if_both_restricted");
    assert!(c.date_matches(d(2024, 1, 1)));
    assert!(c.date_matches(d(2024, 2, 15)));
    assert!(!c.date_matches(d(2024, 1, 2)));
}
#[test]
fn dom_dow_and() {
    let c = c("0 9 15 * *");
    assert_eq!(c.day_rule(), "and_if_either_starts_star");
    assert!(c.date_matches(d(2024, 1, 15)));
    assert!(!c.date_matches(d(2024, 1, 1)));
}
#[test]
fn star_step_and() {
    let c = c("0 9 */2 * MON");
    assert!(c.date_matches(d(2024, 1, 1)));
    assert!(!c.date_matches(d(2024, 1, 8)));
    assert!(!c.date_matches(d(2024, 1, 3)));
}
#[test]
fn explicit_full_range() {
    let c = c("0 9 1-31 * MON");
    assert_eq!(c.day_rule(), "or_if_both_restricted");
    assert!(c.date_matches(d(2024, 1, 2)));
}
#[test]
fn month_required() {
    assert!(!c("0 9 15 JAN MON").date_matches(d(2024, 2, 15)));
}
#[test]
fn description() {
    assert!(describe(&c("0,30 * * * *"), "en").contains("Every hour"));
    assert!(describe(&c("0 9 15 * MON"), "ru").contains("ИЛИ"));
}
#[test]
fn strict_inclusive() {
    let a = find("* * * * *", "UTC", "2024-01-01T12:00:00Z", 2, 1, false);
    let b = find("* * * * *", "UTC", "2024-01-01T12:00:00Z", 2, 1, true);
    assert_eq!(a["occurrences"][0]["utc"], "2024-01-01T12:01:00+00:00");
    assert_eq!(b["occurrences"][0]["utc"], "2024-01-01T12:00:00+00:00");
    assert!(a["examined_dates"].as_u64().unwrap() < 6)
}
#[test]
fn seconds_after() {
    assert_eq!(
        find("* * * * *", "UTC", "2024-01-01T12:00:30.123Z", 1, 1, true)["occurrences"][0]["utc"],
        "2024-01-01T12:01:00+00:00"
    )
}
#[test]
fn aware_other_offset() {
    let r = find(
        "0 9 * * *",
        "Europe/Berlin",
        "2024-01-01T00:00:00-05:00",
        1,
        2,
        false,
    );
    assert_eq!(r["start_local"], "2024-01-01T06:00:00+01:00");
    assert_eq!(r["occurrences"][0]["utc"], "2024-01-01T08:00:00+00:00");
}
#[test]
fn ambiguous_requires_fold() {
    let z = load_zone("America/New_York").unwrap();
    let s = "2024-11-03T01:30:00";
    assert!(parse_start(s, z, None).is_err());
    assert_eq!(
        (parse_start(s, z, Some(1)).unwrap() - parse_start(s, z, Some(0)).unwrap()).num_hours(),
        1
    );
}
#[test]
fn nonexistent_start() {
    assert!(parse_start(
        "2024-03-10T02:30:00",
        load_zone("America/New_York").unwrap(),
        None
    )
    .is_err())
}
#[test]
fn explicit_fold_rejected() {
    assert!(parse_start("2024-01-01T00:00:00Z", load_zone("UTC").unwrap(), Some(0)).is_err())
}
#[test]
fn invalid_start() {
    let z = load_zone("UTC").unwrap();
    for s in [
        "2024-01-01",
        "2024-02-30T00:00",
        "2024-01-01T25:00",
        "bad",
        "2024-01-01T01:00:60",
        "2024-01-01T01:00+00:60",
    ] {
        assert!(parse_start(s, z, None).is_err(), "{s}")
    }
}
#[test]
fn invalid_zone() {
    for z in ["../etc/passwd", "/etc/passwd", "Bad/ImaginaryZone", ""] {
        assert!(load_zone(z).is_err())
    }
}
#[test]
fn spring_gap() {
    let r = find(
        "30 2 * * *",
        "America/New_York",
        "2024-03-09T00:00:00-05:00",
        3,
        5,
        false,
    );
    let dates = r["occurrences"]
        .as_array()
        .unwrap()
        .iter()
        .map(|o| &o["local"].as_str().unwrap()[..10])
        .collect::<Vec<_>>();
    assert_eq!(dates, ["2024-03-09", "2024-03-11", "2024-03-12"]);
    assert!(r["skipped_wall_minutes_checked"].as_u64().unwrap() >= 1);
}
#[test]
fn fall_repeat() {
    let r = find(
        "30 1 * * *",
        "America/New_York",
        "2024-11-03T00:00:00-04:00",
        3,
        5,
        false,
    );
    assert_eq!(r["occurrences"][0]["utc"], "2024-11-03T05:30:00+00:00");
    assert_eq!(r["occurrences"][1]["utc"], "2024-11-03T06:30:00+00:00");
    assert_eq!(r["occurrences"][0]["fold"], 0);
    assert_eq!(r["occurrences"][1]["fold"], 1);
}
#[test]
fn only_second_fold() {
    assert_eq!(
        find(
            "30 1 * * *",
            "America/New_York",
            "2024-11-03T01:45:00-04:00",
            1,
            2,
            false
        )["occurrences"][0]["fold"],
        1
    )
}
#[test]
fn half_hour_fold() {
    let z = load_zone("Australia/Lord_Howe").unwrap();
    let v = wall_instants(d(2024, 4, 7).and_hms_opt(1, 45, 0).unwrap(), z);
    assert_eq!(v.len(), 2);
    assert_eq!((v[1].0 - v[0].0).num_minutes(), 30);
}
#[test]
fn historical_seconds() {
    let r = find(
        "0 12 * * *",
        "Europe/Paris",
        "1900-01-01T00:00:00",
        1,
        2,
        false,
    );
    assert_eq!(r["occurrences"][0]["local"], "1900-01-01T12:00:00+00:09:21");
    assert_eq!(r["occurrences"][0]["utc"], "1900-01-01T11:50:39+00:00")
}
#[test]
fn whole_day_skip() {
    let r = find(
        "0 12 * * *",
        "Pacific/Apia",
        "2011-12-29T00:00:00-10:00",
        3,
        5,
        false,
    );
    assert!(r["occurrences"]
        .as_array()
        .unwrap()
        .iter()
        .all(|o| !o["local"].as_str().unwrap().starts_with("2011-12-30")))
}
#[test]
fn exhausted() {
    let r = find("0 0 31 FEB *", "UTC", "2024-01-01T00:00:00Z", 3, 366, false);
    assert_eq!(r["search_exhausted"], true);
    assert!(r["occurrences"].as_array().unwrap().is_empty())
}
#[test]
fn century_leap() {
    assert!(find(
        "0 0 29 FEB *",
        "UTC",
        "2099-03-01T00:00:00Z",
        1,
        2500,
        false
    )["occurrences"][0]["local"]
        .as_str()
        .unwrap()
        .starts_with("2104-02-29"))
}
#[test]
fn inclusive_end() {
    let r = find("0 0 * * *", "UTC", "2024-01-01T00:00:00Z", 2, 1, false);
    assert_eq!(r["occurrences"].as_array().unwrap().len(), 1);
    assert_eq!(r["occurrences"][0]["utc"], "2024-01-02T00:00:00+00:00");
    assert_eq!(r["search_exhausted"], true)
}
#[test]
fn max_date() {
    assert_eq!(
        find("* * * * *", "UTC", "9999-12-31T23:59:00Z", 1, 10, false)["search_exhausted"],
        true
    )
}
#[test]
fn cancel() {
    let z = load_zone("UTC").unwrap();
    let s = parse_start("2024-01-01T00:00:00Z", z, None).unwrap();
    assert_eq!(
        find_next(&c("* * * * *"), z, s, 1, 1, false, || true, |_, _| {}).unwrap_err(),
        "Cancelled"
    )
}
#[test]
fn bounds() {
    let z = load_zone("UTC").unwrap();
    let s = parse_start("2024-01-01T00:00:00Z", z, None).unwrap();
    for (n, h) in [(0, 1), (1001, 1), (1, 0), (1, 3661)] {
        assert!(find_next(&c("* * * * *"), z, s, n, h, false, || false, |_, _| {}).is_err())
    }
}
#[test]
fn modern_differential() {
    let z = load_zone("America/New_York").unwrap();
    let s = parse_start("2024-11-01T00:00:00Z", z, None).unwrap();
    let end = s + Duration::days(5);
    for (h, m) in [
        (1, 30),
        (2, 30),
        (0, 0),
        (23, 59),
        (12, 4),
        (10, 0),
        (4, 5),
        (18, 26),
        (8, 58),
        (14, 32),
        (22, 18),
        (3, 7),
    ] {
        let cr = c(&format!("{m} {h} * * *"));
        let mut cur = s + Duration::minutes(1);
        let mut reference = vec![];
        while cur <= end {
            let l = cur.with_timezone(&z);
            if l.hour() == h && l.minute() == m {
                reference.push(iso(cur));
            }
            cur += Duration::minutes(1)
        }
        let v = find_next(&cr, z, s, 100, 5, false, || false, |_, _| {}).unwrap();
        assert_eq!(
            v["occurrences"]
                .as_array()
                .unwrap()
                .iter()
                .map(|o| o["utc"].as_str().unwrap().to_string())
                .collect::<Vec<_>>(),
            reference
        );
    }
}
struct Temp(std::path::PathBuf);
impl Temp {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "cron-{}-{}",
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
fn export_new_only() {
    let t = Temp::new();
    let p = t.0.join("report.json");
    let r = find("0 0 * * *", "UTC", "2024-01-01T00:00:00Z", 1, 2, false);
    export_new(&p, &r).unwrap();
    let b = std::fs::read(&p).unwrap();
    assert!(export_new(&p, &r).is_err());
    assert_eq!(b, std::fs::read(p).unwrap())
}
#[test]
fn actual_cli() {
    let o = std::process::Command::new(env!("CARGO_BIN_EXE_crondesk"))
        .args([
            "next",
            "0 9 * * MON-FRI",
            "--tz",
            "UTC",
            "--start",
            "2024-01-05T10:00:00Z",
            "--count",
            "1",
            "--json",
        ])
        .output()
        .unwrap();
    assert!(o.status.success());
    let r: Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(r["occurrences"][0]["utc"], "2024-01-08T09:00:00+00:00")
}
#[test]
fn invalid_cli() {
    let o = std::process::Command::new(env!("CARGO_BIN_EXE_crondesk"))
        .args(["explain", "0 0 * * * command"])
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(2))
}
#[test]
fn caveat() {
    let cr = c("* * * * *");
    let r = find("* * * * *", "UTC", "2024-01-01T00:00:00Z", 1, 1, false);
    assert!(result_text(&cr, &r, "ru").contains("Реальное поведение cron"));
    assert!(r["note"].as_str().unwrap().contains("no task scheduled"));
}

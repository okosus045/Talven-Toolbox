use timecodedesk::*;
#[test]
fn exact_rates() {
    for (n, num, den) in [
        ("23.976", 24000, 1001),
        ("29.97", 30000, 1001),
        ("59.94", 60000, 1001),
    ] {
        let r = rate(n, false).unwrap();
        assert_eq!((r.num, r.den), (num, den));
    }
}
#[test]
fn ndf() {
    assert_eq!(parse("00:01:00:00", "29.97", false).unwrap(), 1800);
    assert_eq!(
        result(1800, "29.97", false).unwrap().seconds_exact,
        "3003/50"
    );
}
#[test]
fn df_30() {
    for (n, s) in [
        (1799, "00:00:59;29"),
        (1800, "00:01:00;02"),
        (17981, "00:09:59;29"),
        (17982, "00:10:00;00"),
        (107892, "01:00:00;00"),
    ] {
        assert_eq!(format_tc(n, "29.97", true).unwrap(), s);
        assert_eq!(parse(s, "29.97", true).unwrap(), n);
    }
}
#[test]
fn df_60() {
    for (n, s) in [
        (3599, "00:00:59;59"),
        (3600, "00:01:00;04"),
        (35964, "00:10:00;00"),
        (215784, "01:00:00;00"),
    ] {
        assert_eq!(format_tc(n, "59.94", true).unwrap(), s);
        assert_eq!(parse(s, "59.94", true).unwrap(), n);
    }
}
#[test]
fn skipped() {
    for s in ["00:01:00;00", "00:01:00;01", "01:59:00;00"] {
        assert!(parse(s, "29.97", true).is_err());
    }
    assert!(parse("00:01:00;03", "59.94", true).is_err());
}
#[test]
fn bad_separator() {
    assert!(parse("00:00:00:00", "29.97", true).is_err());
    assert!(parse("00:00:00;00", "29.97", false).is_err());
}
#[test]
fn invalid_rates_and_labels() {
    assert!(format_tc(1, "25", true).is_err());
    assert!(rate("xyz", false).is_err());
    for x in [
        "00:60:00:00",
        "00:00:60:00",
        "00:00:00:25",
        "x",
        "0:00:00:00",
        "00:00:00:00:00",
    ] {
        assert!(parse(x, "25", false).is_err());
    }
}
#[test]
fn random_roundtrips() {
    let mut x = 44u64;
    for r in RATES {
        for d in [false, true] {
            if rate(r, d).is_err() {
                continue;
            }
            for n in [0, 1, MAX_FRAME] {
                assert_eq!(parse(&format_tc(n, r, d).unwrap(), r, d).unwrap(), n)
            }
            for _ in 0..500 {
                x = x.wrapping_mul(6364136223846793005).wrapping_add(1);
                let n = x % (MAX_FRAME + 1);
                assert_eq!(parse(&format_tc(n, r, d).unwrap(), r, d).unwrap(), n)
            }
        }
    }
}
#[test]
fn sequential_df_boundaries() {
    for (r, n) in [("29.97", 17982), ("59.94", 35964)] {
        for f in n - 20..n + 20 {
            assert_eq!(parse(&format_tc(f, r, true).unwrap(), r, true).unwrap(), f);
        }
    }
}
#[test]
fn no_day_wrap() {
    assert_eq!(
        format_tc(24 * 3600 * 25, "25", false).unwrap(),
        "24:00:00:00"
    );
    assert_eq!(
        format_tc(24 * 107892, "29.97", true).unwrap(),
        "24:00:00;00"
    )
}
#[test]
fn rational_seconds() {
    assert_eq!(from_seconds("1001/30000", "29.97", "exact").unwrap(), 1);
    assert_eq!(from_seconds("1.25", "24", "exact").unwrap(), 30);
    assert_eq!(
        from_seconds(
            "100000000000000000000000000000000000000/240000000000000000000000000000000000000",
            "24",
            "exact"
        )
        .unwrap(),
        10
    );
}
#[test]
fn rounding() {
    assert!(from_seconds("0.02", "25", "exact").is_err());
    for (r, n) in [("floor", 0), ("ceil", 1), ("nearest", 1)] {
        assert_eq!(from_seconds("0.02", "25", r).unwrap(), n)
    }
    assert_eq!(from_seconds("0.01", "25", "nearest").unwrap(), 0);
}
#[test]
fn seconds_invalid() {
    for s in ["-1", "1/0", "NaN", "1e10", "123/", "1/2/3", "1."] {
        assert!(from_seconds(s, "24", "exact").is_err());
    }
}
#[test]
fn offsets() {
    assert_eq!(
        offset("00:00:59;29", 1, "29.97", true).unwrap().timecode,
        "00:01:00;02"
    );
    assert_eq!(
        offset("00:01:00;02", -1, "29.97", true).unwrap().timecode,
        "00:00:59;29"
    );
    assert!(offset("00:00:00:00", -1, "24", false).is_err());
    assert!(offset("00:00:01:00", i128::MAX, "24", false).is_err());
}
#[test]
fn durations() {
    assert_eq!(
        duration("00:00:59;29", "00:01:00;02", "29.97", true, false)
            .unwrap()
            .frame,
        1
    );
    assert_eq!(
        duration("00:00:59;29", "00:01:00;02", "29.97", true, true)
            .unwrap()
            .frame,
        2
    );
    assert!(duration("00:00:01:00", "00:00:00:00", "24", false, false).is_err());
}
#[test]
fn bounds_decimal() {
    assert!(format_tc(MAX_FRAME + 1, "24", false).is_err());
    assert_eq!(
        result(1, "24", false).unwrap().seconds_decimal,
        "0.041666667"
    );
    assert_eq!(
        result(1, "29.97", true).unwrap().seconds_decimal,
        "0.033366667"
    )
}
#[test]
fn cli() {
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_timecodedesk"))
        .args(["format", "17982", "--rate", "29.97", "--drop"])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["timecode"], "00:10:00;00");
}

use chapterdesk::*;
use std::path::PathBuf;
#[test]
fn time_formats() {
    for (s, n) in [
        ("00:00", 0),
        ("1:05", 65),
        ("90:00", 5400),
        ("01:04:30", 3870),
        ("999:59:59", 3599999),
    ] {
        assert_eq!(parse_time(s).unwrap(), n);
        assert_eq!(parse_time(&format_time(n)).unwrap(), n);
    }
}
#[test]
fn bad_times() {
    for s in [
        "-1:00",
        "00:60",
        "1:2",
        "01:60:00",
        "01:2:00",
        "1000:00:00",
        "123456:00",
        "1.5:00",
        "01:00:60",
    ] {
        assert!(parse_time(s).is_err(), "{s}");
    }
}
#[test]
fn valid_end() {
    let r = review("00:00 Intro\n00:03 Next\n1:10:00 Last", Some(4300), true).unwrap();
    assert!(r.valid());
    assert_eq!(
        r.records()
            .unwrap()
            .iter()
            .map(|r| r.end_seconds)
            .collect::<Vec<_>>(),
        vec![Some(3), Some(4200), Some(4300)]
    );
}
#[test]
fn unknown_end() {
    assert_eq!(
        review("01:00 Start", None, false)
            .unwrap()
            .records()
            .unwrap()[0]
            .end_seconds,
        None
    );
}
#[test]
fn duration() {
    assert_eq!(
        review("00:00 Start\n1:00 End", Some(60), false)
            .unwrap()
            .problems[0]
            .code,
        "duration"
    );
    assert!(review("00:00 Start\n00:59 End", Some(60), false)
        .unwrap()
        .valid());
}
#[test]
fn duplicate() {
    assert_eq!(
        review("01:00 A\n00:01:00 B", None, false).unwrap().problems[0].code,
        "duplicate"
    );
}
#[test]
fn order() {
    assert_eq!(
        review("02:00 A\n01:00 B", None, false).unwrap().problems[0].code,
        "order"
    );
}
#[test]
fn zero_opt_in() {
    assert!(review("00:03 Intro", None, false).unwrap().valid());
    assert_eq!(
        review("00:03 Intro", None, true).unwrap().problems[0].code,
        "zero"
    );
}
#[test]
fn invalid_line() {
    let r = review("00:00 Good\nno time\n05:00\n01:70 Nope", None, false).unwrap();
    assert_eq!(
        r.problems.iter().map(|x| x.line).collect::<Vec<_>>(),
        vec![2, 3, 4]
    );
}
#[test]
fn unicode_crlf() {
    let r = review("00:00 Начало\r\n\r\n01:00 Конец", None, false).unwrap();
    assert!(r.valid());
    assert_eq!(r.chapters[1].line, 3);
    assert_eq!(r.chapters[1].title, "Конец");
}
#[test]
fn control_title() {
    for s in [
        "00:00 A\u{1}".to_string(),
        "00:00 ".to_string() + &"a".repeat(301),
        "00:00 A\u{2028}B".into(),
    ] {
        assert!(!review(&s, None, false).unwrap().valid());
    }
}
#[test]
fn limits() {
    for s in [
        "x".repeat(MAX_CHARS + 1),
        "\n".repeat(2500),
        (0..501)
            .map(|i| format!("{i}:00 A"))
            .collect::<Vec<_>>()
            .join("\n"),
    ] {
        assert!(review(&s, None, false).is_err());
    }
}
struct Temp(PathBuf);
impl Temp {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "chapterdesk-test-{}-{}",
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
fn export_new() {
    let t = Temp::new();
    let a = t.0.join("out.txt");
    let b = t.0.join("out.json");
    let r = review("00:00 Start\n01:00 End", Some(90), false).unwrap();
    export(&r, &a, "text").unwrap();
    export(&r, &b, "json").unwrap();
    assert_eq!(
        std::fs::read_to_string(&a).unwrap(),
        "00:00 Start\n01:00 End\n"
    );
    let j: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(b).unwrap()).unwrap();
    assert_eq!(j["chapters"][1]["end_seconds"], 90);
    assert!(export(&r, &a, "text").is_err());
    assert!(export(
        &review("bad", None, false).unwrap(),
        &t.0.join("bad.txt"),
        "text"
    )
    .is_err());
}
#[test]
fn source_unchanged() {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("examples/synthetic.txt");
    let before = std::fs::read(&p).unwrap();
    assert!(review(&read_text(&p).unwrap(), None, false)
        .unwrap()
        .valid());
    assert_eq!(std::fs::read(&p).unwrap(), before);
}
#[test]
fn cli() {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("examples/synthetic.txt");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_chapterdesk"))
        .args(["check", "--file"])
        .arg(p)
        .args(["--duration", "01:10:00", "--require-zero"])
        .output()
        .unwrap();
    assert!(out.status.success());
    let j: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(j["chapter_count"], 4);
    assert!(!String::from_utf8_lossy(&out.stdout).contains("fictional"));
}
#[test]
fn invalid_cli_no_export() {
    let t = Temp::new();
    let p = t.0.join("bad.txt");
    let src = t.0.join("invalid.txt");
    std::fs::write(&src, "bad").unwrap();
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_chapterdesk"))
        .args(["check", "--file"])
        .arg(src)
        .arg("--export-text")
        .arg(&p)
        .output()
        .unwrap();
    assert_eq!(out.status.code(), Some(1));
    assert!(!p.exists());
}

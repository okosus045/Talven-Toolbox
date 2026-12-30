use subtitlefix::*;
const SRT:&str="1\n00:00:01,000 --> 00:00:02,000\nOpen the test window.\n\n2\n00:00:03,000 --> 00:00:05,000\nThe sample has ended.\n";
const VTT:&str="WEBVTT\n\nNOTE Synthetic test document.\n\nSTYLE\n::cue { color: lime; }\n\ncue-a\n00:01.000 --> 00:03.000 align:start\nHello <00:02.000>test.\n\n00:04.000 --> 00:06.000\nDone.\n";
fn d(s: &str, k: &str) -> Document {
    parse_text(s, k).unwrap()
}
fn code(doc: &Document, k: &str) -> bool {
    inspect(doc, 20.0).unwrap().iter().any(|i| i.code == k)
}
#[test]
fn srt_time() {
    assert_eq!(parse_time("01:02:03,456", "srt").unwrap(), 3723456);
    assert_eq!(format_time(3723456, "srt"), "01:02:03,456");
}
#[test]
fn vtt_time() {
    assert_eq!(parse_time("02:03.456", "vtt").unwrap(), 123456);
    assert_eq!(parse_time("01:02:03.456", "vtt").unwrap(), 3723456);
    assert_eq!(format_time(123456, "vtt"), "00:02:03.456");
}
#[test]
fn bad_time() {
    for s in [
        "0:00:01,000",
        "00:60:00,000",
        "00:00:60,000",
        "00:00:00.001",
        "00:00:01,01",
    ] {
        assert!(parse_time(s, "srt").is_err())
    }
}
#[test]
fn negative_time() {
    assert_eq!(parse_time("-00:00:01,500", "srt").unwrap(), -1500)
}
#[test]
fn large_hours() {
    let s = "123:45:06,789";
    assert_eq!(format_time(parse_time(s, "srt").unwrap(), "srt"), s);
}
#[test]
fn srt_parse() {
    let a = d(SRT, "srt");
    let c = a.cues();
    assert_eq!(c.len(), 2);
    assert_eq!(c[0].identifier.as_deref(), Some("1"));
    assert_eq!(c[1].start, 3000);
    assert_eq!(c[0].text, ["Open the test window."]);
}
#[test]
fn vtt_metadata() {
    let a = d(VTT, "vtt");
    assert_eq!(a.cues().len(), 2);
    assert_eq!(a.cues()[0].settings, " align:start");
    let r = render(&a).unwrap();
    for s in ["NOTE Synthetic test document.", "STYLE", "cue-a"] {
        assert!(r.contains(s));
    }
}
#[test]
fn invalid_blocks() {
    let a = d("1\n00:00:99,000 --> 00:00:02,000\nInvalid.\n", "srt");
    assert!(code(&a, "timecode"));
    assert!(render(&a).is_err());
}
#[test]
fn missing_index() {
    assert!(code(
        &d("00:00:01,000 --> 00:00:02,000\nTest.", "srt"),
        "index"
    ))
}
#[test]
fn missing_header() {
    let a = d("00:01.000 --> 00:02.000\nTest.", "vtt");
    assert!(code(&a, "header"));
    assert!(render(&a).is_err())
}
#[test]
fn header_separator() {
    assert!(code(
        &d("WEBVTT\n00:01.000 --> 00:02.000\nTest.", "vtt"),
        "header"
    ))
}
#[test]
fn duplicate_index() {
    assert!(code(
        &d(&SRT.replace("\n2\n", "\n1\n"), "srt"),
        "duplicate_index"
    ))
}
#[test]
fn bom_crlf() {
    assert_eq!(
        d(&format!("\u{feff}{}", SRT.replace("\n", "\r\n")), "srt")
            .cues()
            .len(),
        2
    )
}
struct Temp(std::path::PathBuf);
impl Temp {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "subtitle-{}-{}",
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
fn utf16() {
    let t = Temp::new();
    for little in [true, false] {
        let p = t.0.join(if little { "l.srt" } else { "b.srt" });
        let mut bytes = if little {
            vec![255, 254]
        } else {
            vec![254, 255]
        };
        for c in SRT.encode_utf16() {
            bytes.extend(if little {
                c.to_le_bytes()
            } else {
                c.to_be_bytes()
            })
        }
        std::fs::write(&p, bytes).unwrap();
        assert_eq!(load_document(&p).unwrap().cues().len(), 2);
    }
}
#[test]
fn shift_stretch() {
    let a = retime(&d(SRT, "srt"), 500, "1.5").unwrap();
    assert_eq!((a.cues()[0].start, a.cues()[0].end), (2000, 3500));
    assert_eq!(a.cues()[0].text, ["Open the test window."]);
}
#[test]
fn negative_output() {
    let a = retime(&d(SRT, "srt"), -1500, "1").unwrap();
    assert!(code(&a, "negative"));
    assert!(render(&a).is_err())
}
#[test]
fn shift_negative_input() {
    let a = d("1\n-00:00:01,000 --> 00:00:02,000\nTest.\n", "srt");
    assert!(code(&a, "negative"));
    assert!(render(&retime(&a, 1000, "1").unwrap())
        .unwrap()
        .contains("00:00:00,000 --> 00:00:03,000"))
}
#[test]
fn invalid_duration() {
    for end in ["00:00:01,000", "00:00:00,000"] {
        let a = d(&format!("1\n00:00:01,000 --> {end}\nTest."), "srt");
        assert!(code(&a, "duration"));
        assert!(render(&a).is_err())
    }
}
#[test]
fn overlap() {
    let a = d(&SRT.replace("00:00:03,000", "00:00:01,500"), "srt");
    assert!(code(&a, "overlap"));
    assert!(render(&a).is_ok())
}
#[test]
fn exact_boundary() {
    assert!(!code(
        &d(&SRT.replace("00:00:03,000", "00:00:02,000"), "srt"),
        "overlap"
    ))
}
#[test]
fn reading_speed() {
    assert!(inspect(&d(SRT, "srt"), 4.0)
        .unwrap()
        .iter()
        .any(|i| i.code == "reading_speed"));
    assert_eq!(visible_chars(&["<i>Hello</i> &amp; test".into()]), 12)
}
#[test]
fn inline_retime() {
    assert!(render(&retime(&d(VTT, "vtt"), 1000, "2").unwrap())
        .unwrap()
        .contains("<00:00:05.000>"))
}
#[test]
fn inline_outside() {
    let a = d(&VTT.replace("<00:02.000>", "<00:09.000>"), "vtt");
    assert!(code(&a, "inline_timestamp"));
    assert!(render(&a).is_err())
}
#[test]
fn invalid_parameters() {
    for (s, f) in [(86400001, "1"), (0, "0"), (0, "nan"), (0, "bad"), (0, "11")] {
        assert!(retime(&d(SRT, "srt"), s, f).is_err())
    }
}
#[test]
fn half_away() {
    let a = retime(&d("1\n00:00:00,001 --> 00:00:00,003\nX", "srt"), 0, "0.5").unwrap();
    assert_eq!((a.cues()[0].start, a.cues()[0].end), (1, 2));
    assert_eq!(
        transformed_time(-1, 0, &factor_value("0.5").unwrap()).unwrap(),
        -1
    )
}
#[test]
fn preview_redaction() {
    let a = d(SRT, "srt");
    assert!(!describe(&a, &retime(&a, 100, "1").unwrap(), 20.0, 20)
        .unwrap()
        .contains("Open the test window"))
}
#[test]
fn new_only_format() {
    let t = Temp::new();
    let p = t.0.join("out.srt");
    let a = d(SRT, "srt");
    export(&a, &p).unwrap();
    let old = std::fs::read(&p).unwrap();
    assert!(export(&retime(&a, 500, "1").unwrap(), &p).is_err());
    assert_eq!(old, std::fs::read(&p).unwrap());
    assert!(export(&a, &t.0.join("bad.vtt")).is_err());
}
#[test]
fn cli_actual() {
    let t = Temp::new();
    let p = t.0.join("input.srt");
    let o = t.0.join("out.srt");
    std::fs::write(&p, SRT).unwrap();
    let run = |mode: &str, apply: bool| {
        let mut cmd = std::process::Command::new(env!("CARGO_BIN_EXE_subtitlefix"));
        cmd.arg(mode).arg(&p);
        if mode == "export" {
            cmd.arg(&o);
        }
        cmd.args(["--shift-ms", "500"]);
        if apply {
            cmd.arg("--apply");
        }
        cmd.output().unwrap()
    };
    let r = run("preview", false);
    assert!(r.status.success());
    assert!(String::from_utf8_lossy(&r.stdout).contains("00:00:01,500"));
    assert_eq!(run("export", false).status.code(), Some(2));
    assert!(!o.exists());
    assert!(run("export", true).status.success());
    assert!(std::fs::read_to_string(o).unwrap().contains("00:00:01,500"));
    assert_eq!(std::fs::read_to_string(p).unwrap(), SRT)
}

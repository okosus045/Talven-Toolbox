use dataslice::*;
use std::{fs, path::PathBuf, sync::atomic::AtomicBool};
struct Fixture {
    d: tempfile::TempDir,
    p: PathBuf,
    dest: PathBuf,
}
impl Fixture {
    fn new(text: &str) -> Self {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("source.csv");
        let dest = d.path().join("parts");
        fs::write(&p, text).unwrap();
        Self { d, p, dest }
    }
    fn sizes(&self, r: &Report) {
        assert_eq!(
            r.total_bytes,
            r.parts
                .iter()
                .map(|p| fs::metadata(self.dest.join(&p.filename)).unwrap().len())
                .sum::<u64>()
        );
        for p in &r.parts {
            assert_eq!(
                fs::metadata(self.dest.join(&p.filename)).unwrap().len(),
                p.bytes
            );
        }
        assert_eq!(
            serde_json::from_str::<serde_json::Value>(
                &fs::read_to_string(self.dest.join("COMPLETE.json")).unwrap()
            )
            .unwrap(),
            serde_json::to_value(r).unwrap()
        );
    }
}
fn options() -> Options {
    Options {
        rows_per_part: Some(1),
        delimiter: "comma".into(),
        ..Options::default()
    }
}
#[test]
fn multiline() {
    let f =
        Fixture::new("id,text\n1,\"line one\nline two\"\n2,\"\"\"quoted\"\", value\"\n3,last\n");
    let o = Options {
        rows_per_part: Some(2),
        ..options()
    };
    let before = fs::read(&f.p).unwrap();
    let p = preview(&f.p, &o, None).unwrap();
    assert_eq!(p.report.part_count, 2);
    assert!(!f.dest.exists());
    assert_eq!(fs::read_dir(f.d.path()).unwrap().count(), 1);
    let r = split(&f.p, &f.dest, &o, Some(&p), None).unwrap();
    f.sizes(&r);
    assert_eq!(fs::read(&f.p).unwrap(), before);
    assert!(fs::read_to_string(f.dest.join("part-000001.csv"))
        .unwrap()
        .contains("\"line one\nline two\""));
}
#[test]
fn exact_bytes() {
    let f = Fixture::new("id,text\n1,a\n2,\"line\nnext\"\n3,пример\n4,last\n");
    let o = Options {
        rows_per_part: None,
        byte_budget: Some(45),
        ..options()
    };
    let p = preview(&f.p, &o, None).unwrap();
    assert!(p.report.part_count > 1);
    let r = split(&f.p, &f.dest, &o, Some(&p), None).unwrap();
    f.sizes(&r);
    assert!(r.parts.iter().all(|p| p.bytes <= 45));
}
#[test]
fn ambiguous() {
    let f=Fixture::new("name;label,secret\nalice,\"PRIVATE_ONE;part1\nPRIVATE_TWO;part2\"\nbob,\"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4\"\n");
    let o = Options::default();
    assert!(preview(&f.p, &o, None)
        .unwrap_err()
        .contains("Multiple plausible"));
    assert_eq!(preview(&f.p, &options(), None).unwrap().report.data_rows, 2);
}
#[test]
fn budget_too_small() {
    let f = Fixture::new("header,title\n1,very long value very long value very long value\n");
    let o = Options {
        rows_per_part: None,
        byte_budget: Some(40),
        ..options()
    };
    assert!(split(&f.p, &f.dest, &o, None, None).is_err());
    assert!(!f.dest.exists());
    assert_eq!(fs::read_dir(f.d.path()).unwrap().count(), 1);
}
#[test]
fn bom() {
    let f = Fixture::new("a,b\nx,y\n");
    let a = preview(&f.p, &options(), None).unwrap().report;
    let b = preview(
        &f.p,
        &Options {
            bom: false,
            ..options()
        },
        None,
    )
    .unwrap()
    .report;
    assert_eq!(a.total_bytes - b.total_bytes, 3);
}
#[test]
fn utf16() {
    let f = Fixture::new("");
    let mut raw = vec![0xff, 0xfe];
    for c in "имя\tnote\nпример\t\"a\tb\nc\"\n".encode_utf16() {
        raw.extend(c.to_le_bytes());
    }
    fs::write(&f.p, raw).unwrap();
    let r = split(&f.p, &f.dest, &Options::default(), None, None).unwrap();
    assert_eq!(r.input_encoding, "utf-16");
    assert_eq!(r.output_delimiter, "tab");
    f.sizes(&r);
}
#[test]
fn out_delim() {
    let f = Fixture::new("a,b\nx,y\n");
    let o = Options {
        output_delimiter: "tab".into(),
        ..options()
    };
    let r = split(&f.p, &f.dest, &o, None, None).unwrap();
    assert_eq!(r.parts[0].filename, "part-000001.tsv");
    assert!(fs::read_to_string(f.dest.join(&r.parts[0].filename))
        .unwrap()
        .contains("\"x\"\t\"y\""));
}
#[test]
fn legacy() {
    let f = Fixture::new("");
    fs::write(&f.p, b"a,b\n\xff,1\n").unwrap();
    assert!(preview(&f.p, &options(), None).is_err());
    assert_eq!(
        preview(
            &f.p,
            &Options {
                encoding: "cp1251".into(),
                ..options()
            },
            None
        )
        .unwrap()
        .report
        .data_rows,
        1
    );
}
#[test]
fn formula_warning() {
    let f = Fixture::new("a,b\n=SUM(A1),-2\n");
    let r = split(&f.p, &f.dest, &options(), None, None).unwrap();
    assert_eq!(r.formula_like_source_cells, 2);
    assert_eq!(r.formula_cells_escaped_in_output, 0);
    assert!(fs::read_to_string(f.dest.join("part-000001.csv"))
        .unwrap()
        .contains("\"=SUM(A1)\""));
}
#[test]
fn formula_escape_header() {
    let f = Fixture::new("=a,b\n1,＋x\n2,z\n");
    let o = Options {
        escape_formulas: true,
        ..options()
    };
    let r = split(&f.p, &f.dest, &o, None, None).unwrap();
    assert_eq!(r.formula_like_header_cells, 1);
    assert_eq!(r.formula_cells_escaped_in_output, 3);
    assert!(fs::read_to_string(f.dest.join("part-000001.csv"))
        .unwrap()
        .contains("\"'＋x\""));
}
#[test]
fn ragged() {
    let f = Fixture::new("a,b\nx\ny,z,q\n");
    let r = split(&f.p, &f.dest, &options(), None, None).unwrap();
    assert_eq!(r.ragged_data_rows, 2);
    assert!(fs::read_to_string(f.dest.join("part-000002.csv"))
        .unwrap()
        .contains("\"y\",\"z\",\"q\""));
}
#[test]
fn header_only() {
    let f = Fixture::new("a,b\n");
    let r = split(&f.p, &f.dest, &options(), None, None).unwrap();
    assert_eq!((r.part_count, r.data_rows), (1, 0));
    f.sizes(&r);
}
#[test]
fn no_header() {
    let f = Fixture::new("a,b\nx,y\n");
    let o = Options {
        header: false,
        ..options()
    };
    let r = split(&f.p, &f.dest, &o, None, None).unwrap();
    assert_eq!((r.data_rows, r.part_count), (2, 2));
    assert!(fs::read_to_string(f.dest.join("part-000001.csv"))
        .unwrap()
        .contains("\"a\",\"b\""));
}
#[test]
fn empty() {
    let f = Fixture::new("");
    assert!(preview(&f.p, &options(), None).is_err());
}
#[test]
fn malformed() {
    let f = Fixture::new("a,b\n1,\"bad\n");
    assert!(preview(&f.p, &options(), None).is_err());
}
#[test]
fn limits() {
    let f = Fixture::new("a,b\n1,x\n2,y\n");
    assert!(preview(
        &f.p,
        &Options {
            max_parts: 1,
            ..options()
        },
        None
    )
    .is_err());
    assert!(preview(
        &f.p,
        &Options {
            max_rows: 1,
            ..options()
        },
        None
    )
    .is_err());
}
#[test]
fn existing() {
    let f = Fixture::new("a,b\n1,x\n");
    fs::create_dir(&f.dest).unwrap();
    fs::write(f.dest.join("keep"), b"keep").unwrap();
    assert!(split(&f.p, &f.dest, &options(), None, None).is_err());
    assert_eq!(fs::read(f.dest.join("keep")).unwrap(), b"keep");
}
#[test]
fn stale() {
    let f = Fixture::new("a,b\n1,x\n");
    let p = preview(&f.p, &options(), None).unwrap();
    fs::write(&f.p, "a,b\n2,changed\n").unwrap();
    assert!(split(&f.p, &f.dest, &options(), Some(&p), None)
        .unwrap_err()
        .contains("changed"));
    assert!(!f.dest.exists());
}
#[test]
fn cancelled() {
    let f = Fixture::new("a,b\n1,x\n");
    let c = AtomicBool::new(true);
    assert!(split(&f.p, &f.dest, &options(), None, Some(&c))
        .unwrap_err()
        .contains("cancelled"));
    assert!(!f.dest.exists());
}
#[test]
fn privacy() {
    let f = Fixture::new("private-header,b\nprivate-value,test\n");
    let p = preview(&f.p, &options(), None).unwrap();
    let json = serde_json::to_string(&p.report).unwrap();
    assert!(!json.contains("private"));
    assert!(!json.contains(f.p.to_str().unwrap()));
}
#[test]
fn cli() {
    let f = Fixture::new("a,b\n1,x\n2,y\n");
    let bin = env!("CARGO_BIN_EXE_dataslice");
    let out = std::process::Command::new(bin)
        .args([
            "preview",
            "--file",
            f.p.to_str().unwrap(),
            "--rows",
            "1",
            "--delimiter",
            "comma",
        ])
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(!f.dest.exists());
    let a: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    let out = std::process::Command::new(bin)
        .args([
            "split",
            "--file",
            f.p.to_str().unwrap(),
            "--rows",
            "1",
            "--delimiter",
            "comma",
            "--output-dir",
            f.dest.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert_eq!(
        a,
        serde_json::from_slice::<serde_json::Value>(&out.stdout).unwrap()
    );
}

use csvquoteroundtrip::*;
#[test]
fn equality() {
    let s = "a,b\r\n\"x,y\",\"quote\"\"here\"\n\"multi\r\nline\",\n\n\"\u{feff}inside\"";
    for dest in ["comma", "tab", "semicolon", "pipe"] {
        for quote in [false, true] {
            let (r, o) = roundtrip(s, "comma", dest, quote, true).unwrap();
            assert!(r.roundtrip_equal);
            assert_eq!(parse(s, "comma").unwrap(), parse(&o, dest).unwrap());
        }
    }
}
#[test]
fn malformed() {
    assert!(roundtrip("a,\"bad", "comma", "tab", false, false).is_err());
    assert!(roundtrip("a,b\"bad", "comma", "tab", false, false).is_err());
    assert!(roundtrip("a,b", "auto", "tab", false, false).is_err())
}
#[test]
fn formula() {
    let (r, o) = roundtrip("a,b\n=1,+x", "comma", "comma", true, false).unwrap();
    assert_eq!(r.formula_like_cells, 2);
    assert!(o.contains("=1"))
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("input.csv");
    let o = d.path().join("out.tsv");
    let report = d.path().join("r.json");
    std::fs::write(&p, "a,b\nprivate,x").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_csvquoteroundtrip"))
            .arg(&p)
            .args(["--dest", "tab", "--output"])
            .arg(&o)
            .arg("--report")
            .arg(&report)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(report).unwrap().contains("private"));
    assert_eq!(std::fs::read_to_string(o).unwrap(), "a\tb\nprivate\tx\n")
}
#[test]
fn one_bom_only() {
    let input = "\u{feff}\u{feff}a,b";
    let (r, o) = roundtrip(input, "comma", "comma", false, false).unwrap();
    assert!(r.roundtrip_equal);
    assert_eq!(parse(&o, "comma").unwrap()[0][0], "\u{feff}a")
}

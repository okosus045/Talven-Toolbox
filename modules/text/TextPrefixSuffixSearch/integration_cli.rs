use std::{fs, path::PathBuf, process::Command};
use textprefixsuffixsearch::*;
fn temp() -> (tempfile::TempDir, PathBuf) {
    let t = tempfile::tempdir().unwrap();
    let p = if cfg!(windows) {
        t.path().into()
    } else {
        t.path().canonicalize().unwrap()
    };
    (t, p)
}
#[test]
fn combined_positions() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "A-secret-Z\r\nA-other\rx-Z\n a-Match-z ").unwrap();
    let r = search(
        &f,
        &Options {
            prefix: Some("a".into()),
            suffix: Some("z".into()),
            trim: true,
            ignore_case: true,
            preview: false,
        },
    )
    .unwrap();
    assert_eq!(
        (
            r.summary.prefix_matches,
            r.summary.suffix_matches,
            r.summary.matches
        ),
        (3, 3, 2)
    );
    assert_eq!(r.summary.positions, vec![1, 4]);
    assert!(r.preview.is_empty());
}
#[test]
fn cli_preview_and_report_hidden() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "start-synthetic-private-end").unwrap();
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_textprefixsuffixsearch"));
        cmd.arg(&f).args(["--prefix", "start"]);
        cmd
    };
    let o = run().output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
    let r = p.join("report");
    let o = run()
        .arg("--preview")
        .arg("--report")
        .arg(&r)
        .output()
        .unwrap();
    assert!(String::from_utf8_lossy(&o.stdout).contains("synthetic-private"));
    assert!(!fs::read_to_string(r).unwrap().contains("synthetic-private"));
}

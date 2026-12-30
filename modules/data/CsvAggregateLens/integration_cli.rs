use csvaggregatelens::*;
use std::{fs, path::PathBuf, process::Command};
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
fn fixed_and_private() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(
        &f,
        "g,v\nprivate,0.10\nprivate,0.20\nprivate,-0.05\nprivate,0.001\nprivate,\n",
    )
    .unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_csvaggregatelens"))
        .arg(&f)
        .args(["--group", "1", "--sum", "2"])
        .output()
        .unwrap();
    assert!(o.status.success());
    let s = String::from_utf8(o.stdout).unwrap();
    assert!(!s.contains("private") && !s.contains("0.25"));
    let r = inspect(
        &f,
        &Options {
            group: 1,
            sum: Some(2),
            scale: 2,
            include_labels: true,
            include_sums: true,
        },
    )
    .unwrap();
    assert_eq!(r.groups[0].sum.as_deref(), Some("0.25"));
    assert_eq!(r.invalid_sum_cells, 1);
    assert_eq!(r.missing_sum_cells, 1);
}
#[test]
fn invalid_columns() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "a,b\n1,2").unwrap();
    assert!(inspect(
        &f,
        &Options {
            group: 3,
            sum: None,
            scale: 2,
            include_labels: false,
            include_sums: false
        }
    )
    .is_err());
}

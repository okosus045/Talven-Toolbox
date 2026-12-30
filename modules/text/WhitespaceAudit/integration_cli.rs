use std::{fs, path::PathBuf, process::Command};
use whitespaceaudit::*;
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
fn endings_and_preserve() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "α \r\n\tx\t\ry\nz").unwrap();
    let r = review(&f, Endings::Lf, true, Some(2)).unwrap();
    let s = &r.summary;
    assert_eq!(
        (s.lines, s.lf, s.crlf, s.cr, s.tab_count, s.trailing_lines),
        (4, 1, 1, 1, 2, 2)
    );
    assert!(!s.final_newline);
    let o = p.join("copy");
    export(&o, &r, true).unwrap();
    assert_eq!(fs::read_to_string(&o).unwrap(), "α\n  x\ny\nz");
    assert!(export(&o, &r, true).is_err());
}
#[test]
fn cli_confirmation() {
    let (_t, p) = temp();
    let f = p.join("a");
    fs::write(&f, "private \r\n").unwrap();
    let o = p.join("b");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_whitespaceaudit"));
        c.arg(&f).args(["--endings", "lf", "--output"]).arg(&o);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let r = run().arg("--confirm-normalize").output().unwrap();
    assert!(r.status.success());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("private"));
    assert_eq!(fs::read_to_string(&o).unwrap(), "private \n");
}

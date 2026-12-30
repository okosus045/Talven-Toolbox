use std::{fs, path::PathBuf, process::Command};
use textencodingcheck::*;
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
fn bom_and_strict_errors() {
    let (_t, p) = temp();
    let f = p.join("a");
    for data in [
        vec![0xff, 0xfe, 0x00, 0xd8],
        vec![0xfe, 0xff, 0x41],
        vec![0xff, 0xfe, 0, 0],
        vec![0xff],
    ] {
        fs::write(&f, data).unwrap();
        assert!(!inspect(&f).unwrap().summary.valid)
    }
    fs::write(&f, [0xef, 0xbb, 0xbf, b'x']).unwrap();
    assert_eq!(inspect(&f).unwrap().summary.detected_bom, "utf8");
}
#[test]
fn cli_utf16_conversion() {
    let (_t, p) = temp();
    let f = p.join("src");
    let mut b = vec![0xfe, 0xff];
    for u in "Привет".encode_utf16() {
        b.extend(u.to_be_bytes())
    }
    fs::write(&f, &b).unwrap();
    let out = p.join("utf8");
    let run = || {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_textencodingcheck"));
        cmd.arg(&f).arg("--output").arg(&out);
        cmd
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    let o = run().arg("--confirm-conversion").output().unwrap();
    assert!(o.status.success());
    assert!(!String::from_utf8_lossy(&o.stdout).contains("Привет"));
    assert_eq!(fs::read_to_string(&out).unwrap(), "Привет");
    assert_eq!(fs::read(&f).unwrap(), b);
    assert_eq!(
        run()
            .arg("--confirm-conversion")
            .output()
            .unwrap()
            .status
            .code(),
        Some(2)
    );
}

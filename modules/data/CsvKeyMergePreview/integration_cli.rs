use csvkeymergepreview::*;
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
fn cardinality_block() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, "id,x\nsecret-id,a\nsecret-id,b\n,blank").unwrap();
    fs::write(&b, "id,y\nsecret-id,c\nsecret-id,d").unwrap();
    let r = plan(
        &a,
        &b,
        &Options {
            left_key: 1,
            right_key: 1,
            trim: false,
            ignore_case: false,
        },
    )
    .unwrap();
    assert_eq!(r.summary.potential_pairs, 4);
    assert_eq!(r.summary.left_blank_keys, 1);
    assert!(!r.summary.exportable);
    assert!(!serde_json::to_string(&r.summary)
        .unwrap()
        .contains("secret-id"));
    assert!(export(&p.join("out"), &r, true).is_err());
}
#[test]
fn cli_one_to_one() {
    let (_t, p) = temp();
    let a = p.join("a");
    let b = p.join("b");
    fs::write(&a, "id,x\nA,one\nB,two").unwrap();
    fs::write(&b, "key,y\nA,three").unwrap();
    let out = p.join("o");
    let run = || {
        let mut c = Command::new(env!("CARGO_BIN_EXE_csvkeymergepreview"));
        c.args([&a, &b]).arg("--output").arg(&out);
        c
    };
    assert_eq!(run().output().unwrap().status.code(), Some(2));
    assert_eq!(
        run().arg("--confirm-merge").output().unwrap().status.code(),
        Some(1)
    );
    assert!(fs::read_to_string(&out)
        .unwrap()
        .contains("\"A\",\"one\",\"A\",\"three\""));
    assert_eq!(
        run().arg("--confirm-merge").output().unwrap().status.code(),
        Some(2)
    );
}

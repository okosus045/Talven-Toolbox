use safebulkedit::*;
use std::{fs, path::PathBuf, sync::atomic::AtomicBool};
struct Fixture {
    _d: tempfile::TempDir,
    p: PathBuf,
    dest: PathBuf,
}
impl Fixture {
    fn new() -> Self {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("a.txt");
        fs::write(&p, b"old\r\nold\n").unwrap();
        let dest = d.path().join("out");
        fs::create_dir(&dest).unwrap();
        Self { _d: d, p, dest }
    }
    fn preview(&self) -> Vec<Edit> {
        preview(&[self.p.clone()], "old", "new", None).unwrap()
    }
}
#[test]
fn preview_counts() {
    let f = Fixture::new();
    let edits = f.preview();
    assert_eq!(edits[0].count, 2);
    assert_eq!(edits[0].new, b"new\r\nnew\n");
    assert_eq!(fs::read(f.p).unwrap(), edits[0].old);
}
#[test]
fn bom() {
    let f = Fixture::new();
    fs::write(&f.p, b"\xef\xbb\xbfold").unwrap();
    assert_eq!(f.preview()[0].new, b"\xef\xbb\xbfnew");
}
#[test]
fn literal() {
    let f = Fixture::new();
    fs::write(&f.p, b"a.b aXb").unwrap();
    assert_eq!(preview(&[f.p], "a.b", "x", None).unwrap()[0].new, b"x aXb");
}
#[test]
fn empty_replace() {
    let f = Fixture::new();
    assert_eq!(preview(&[f.p], "old", "", None).unwrap()[0].new, b"\r\n\n");
}
#[test]
fn invalid_find() {
    let f = Fixture::new();
    assert!(preview(&[f.p], "", "x", None).is_err());
}
#[test]
fn invalid_encoding() {
    let f = Fixture::new();
    fs::write(&f.p, b"\xff\xfe").unwrap();
    assert!(preview(&[f.p], "a", "b", None).is_err());
}
#[test]
fn binary() {
    let f = Fixture::new();
    fs::write(&f.p, b"\0").unwrap();
    assert!(preview(&[f.p], "a", "b", None).is_err());
}
#[test]
fn duplicate() {
    let f = Fixture::new();
    assert!(preview(&[f.p.clone(), f.p], "old", "new", None).is_err());
}
#[test]
fn collision() {
    let f = Fixture::new();
    let p = f.dest.join("A.TXT");
    fs::write(&p, b"old").unwrap();
    assert!(preview(&[f.p, p], "old", "new", None).is_err());
}
#[cfg(unix)]
#[test]
fn link() {
    let f = Fixture::new();
    let p = f.dest.join("alias");
    std::os::unix::fs::symlink(&f.p, &p).unwrap();
    assert!(preview(&[p], "old", "new", None).is_err());
}
#[test]
fn export_copies() {
    let f = Fixture::new();
    let e = f.preview();
    export(&e, &f.dest, None).unwrap();
    assert_eq!(fs::read(f.dest.join("a.txt")).unwrap(), e[0].new);
    assert_eq!(fs::read(f.p).unwrap(), e[0].old);
}
#[test]
fn nonempty() {
    let f = Fixture::new();
    fs::write(f.dest.join("keep"), b"keep").unwrap();
    assert!(export(&f.preview(), &f.dest, None).is_err());
    assert_eq!(fs::read(f.dest.join("keep")).unwrap(), b"keep");
}
#[test]
fn stale() {
    let f = Fixture::new();
    let e = f.preview();
    fs::write(&f.p, b"changed").unwrap();
    assert!(export(&e, &f.dest, None).is_err());
    assert_eq!(fs::read_dir(f.dest).unwrap().count(), 0);
}
#[test]
fn no_cleanup() {
    let f = Fixture::new();
    fs::write(f.dest.join("foreign"), b"ok").unwrap();
    assert!(export(&f.preview(), &f.dest, None).is_err());
    assert_eq!(fs::read(f.dest.join("foreign")).unwrap(), b"ok");
}
#[test]
fn cancel() {
    let f = Fixture::new();
    let c = AtomicBool::new(true);
    assert!(preview(&[f.p], "old", "new", Some(&c)).is_err());
}
#[test]
fn privacy() {
    let f = Fixture::new();
    let s = serde_json::to_string(&counts(&f.preview())).unwrap();
    assert!(!s.contains("old"));
    assert!(!s.contains("a.txt"));
}
#[test]
fn diff() {
    let f = Fixture::new();
    let s = local_diff(&f.preview()[0]);
    assert!(s.contains("old␍␊"));
    assert!(s.contains("new"));
}
#[test]
fn oversized() {
    let f = Fixture::new();
    fs::File::create(&f.p)
        .unwrap()
        .set_len(5 * 1024 * 1024)
        .unwrap();
    assert!(preview(&[f.p], "old", "new", None).is_err());
}
#[test]
fn cli() {
    let f = Fixture::new();
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_safebulkedit"))
        .args([
            "preview",
            f.p.to_str().unwrap(),
            "--find",
            "old",
            "--replace",
            "new",
        ])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["total_matches"], 2);
}
#[test]
fn hardlink() {
    let f = Fixture::new();
    let p = f.dest.join("other");
    fs::hard_link(&f.p, &p).unwrap();
    assert!(preview(&[f.p, p], "old", "new", None).is_err());
}
#[test]
fn stale_replacement_identity() {
    let f = Fixture::new();
    let e = f.preview();
    fs::rename(&f.p, f.dest.join("old")).unwrap();
    fs::write(&f.p, &e[0].old).unwrap();
    assert!(export(&e, &f.dest, None).is_err());
}

use filesplitproof::{load_manifest, rejoin, split};
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "fsp-{}-{:?}",
        std::process::id(),
        std::thread::current().id()
    ));
    let _ = fs::create_dir_all(&p);
    if cfg!(windows) {
        p
    } else {
        p.canonicalize().unwrap()
    }
}
fn run(args: &[&str]) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_filesplitproof"))
        .args(args)
        .output()
        .unwrap()
}
#[test]
fn roundtrip_cli() {
    let p = temp();
    let input = p.join("FIXTURE_PRIVATE.bin");
    fs::write(&input, b"abcdefghij").unwrap();
    let parts = p.join("parts");
    let r = run(&[
        "split",
        input.to_str().unwrap(),
        parts.to_str().unwrap(),
        "--part-bytes",
        "3",
    ]);
    assert!(r.status.success(), "{:?}", r.stderr);
    assert!(!String::from_utf8_lossy(&r.stdout).contains("FIXTURE_PRIVATE"));
    let manifest = parts.join("manifest.json");
    let m = load_manifest(&manifest).unwrap();
    assert_eq!(
        m.parts.iter().map(|x| x.bytes).collect::<Vec<_>>(),
        [3, 3, 3, 1]
    );
    let out = p.join("out");
    let r = run(&[
        "rejoin",
        manifest.to_str().unwrap(),
        parts.to_str().unwrap(),
        out.to_str().unwrap(),
    ]);
    assert!(r.status.success(), "{:?}", r.stderr);
    assert_eq!(fs::read(out).unwrap(), b"abcdefghij");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn empty() {
    let p = temp();
    let input = p.join("empty");
    fs::write(&input, b"").unwrap();
    let parts = p.join("parts");
    let m = split(&input, &parts, 5, &AtomicBool::new(false), |_, _| {}).unwrap();
    assert_eq!(m.parts.len(), 1);
    assert_eq!(m.parts[0].bytes, 0);
    let out = p.join("out");
    rejoin(
        &parts.join("manifest.json"),
        &parts,
        &out,
        &AtomicBool::new(false),
        |_, _| {},
    )
    .unwrap();
    assert_eq!(fs::read(out).unwrap(), b"");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn tamper_cleanup() {
    let p = temp();
    let input = p.join("a");
    fs::write(&input, b"abcdef").unwrap();
    let parts = p.join("parts");
    split(&input, &parts, 3, &AtomicBool::new(false), |_, _| {}).unwrap();
    fs::write(parts.join("part-000002.bin"), b"xyz").unwrap();
    let out = p.join("out");
    assert!(rejoin(
        &parts.join("manifest.json"),
        &parts,
        &out,
        &AtomicBool::new(false),
        |_, _| {}
    )
    .is_err());
    #[cfg(unix)]
    assert!(!out.exists());
    assert_eq!(fs::read(input).unwrap(), b"abcdef");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn overwrite() {
    let p = temp();
    let input = p.join("a");
    fs::write(&input, b"x").unwrap();
    let parts = p.join("parts");
    fs::create_dir(&parts).unwrap();
    assert!(split(&input, &parts, 1, &AtomicBool::new(false), |_, _| {}).is_err());
    let other = p.join("other");
    split(&input, &other, 1, &AtomicBool::new(false), |_, _| {}).unwrap();
    assert!(rejoin(
        &other.join("manifest.json"),
        &other,
        &input,
        &AtomicBool::new(false),
        |_, _| {}
    )
    .is_err());
    assert_eq!(fs::read(input).unwrap(), b"x");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn invalid_manifest() {
    let p = temp();
    let f = p.join("bad.json");
    let h = "0".repeat(64);
    fs::write(&f,format!(r#"{{"schema":1,"algorithm":"sha256","bytes":1,"part_bytes":1,"sha256":"{h}","parts":[{{"name":"../file","bytes":1,"sha256":"{h}"}}]}}"#)).unwrap();
    assert!(load_manifest(&f).is_err());
    fs::write(&f, r#"{"schema":1,"schema":1}"#).unwrap();
    assert!(load_manifest(&f).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cancellation() {
    let p = temp();
    let f = p.join("a");
    fs::write(&f, b"abc").unwrap();
    let out = p.join("parts");
    assert!(split(&f, &out, 1, &AtomicBool::new(true), |_, _| {}).is_err());
    assert!(!out.exists());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn bounds() {
    let p = temp();
    let f = p.join("a");
    fs::write(&f, vec![0; 513]).unwrap();
    assert!(split(&f, &p.join("parts"), 1, &AtomicBool::new(false), |_, _| {}).is_err());
    assert!(split(&f, &p.join("parts"), 0, &AtomicBool::new(false), |_, _| {}).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn symlink_refused() {
    let p = temp();
    let f = p.join("a");
    fs::write(&f, b"x").unwrap();
    let l = p.join("link");
    std::os::unix::fs::symlink(&f, &l).unwrap();
    assert!(split(&l, &p.join("parts"), 1, &AtomicBool::new(false), |_, _| {}).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn midstream_cancel() {
    let p = temp();
    let input = p.join("a");
    fs::write(&input, b"abcdef").unwrap();
    let out = p.join("parts");
    let c = AtomicBool::new(false);
    assert!(split(&input, &out, 3, &c, |_, _| c
        .store(true, std::sync::atomic::Ordering::Relaxed))
    .is_err());
    assert!(out.is_dir());
    #[cfg(unix)]
    assert_eq!(fs::read_dir(&out).unwrap().count(), 0);
    assert_eq!(fs::read(input).unwrap(), b"abcdef");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn whole_digest_rejected() {
    let p = temp();
    let input = p.join("a");
    fs::write(&input, b"abcdef").unwrap();
    let out = p.join("parts");
    let mut m = split(&input, &out, 3, &AtomicBool::new(false), |_, _| {}).unwrap();
    m.sha256 = "0".repeat(64);
    let bad = p.join("bad.json");
    fs::write(&bad, serde_json::to_vec(&m).unwrap()).unwrap();
    assert!(rejoin(
        &bad,
        &out,
        &p.join("new"),
        &AtomicBool::new(false),
        |_, _| {}
    )
    .is_err());
    #[cfg(unix)]
    assert!(!p.join("new").exists());
    fs::remove_dir_all(p).unwrap();
}

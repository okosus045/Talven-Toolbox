use std::{fs, path::PathBuf, process::Command};
const SHA: &str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "dp-cli-{}-{:?}",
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
#[test]
fn cli_match_report() {
    let p = temp();
    let f = p.join("FIXTURE_PRIVATE.zip");
    fs::write(&f, b"").unwrap();
    let out = p.join("report.json");
    let r = Command::new(env!("CARGO_BIN_EXE_downloadproof"))
        .args([
            f.to_str().unwrap(),
            "--checksum",
            SHA,
            "--report",
            out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let json: serde_json::Value = serde_json::from_slice(&fs::read(out).unwrap()).unwrap();
    assert_eq!(json["files"][0]["status"], "match");
    assert!(!json.to_string().contains("FIXTURE_PRIVATE"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_mismatch() {
    let p = temp();
    let f = p.join("a.zip");
    fs::write(&f, b"x").unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_downloadproof"))
        .args([f.to_str().unwrap(), "--checksum", SHA])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(1));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_manifest_missing() {
    let p = temp();
    let f = p.join("a.zip");
    fs::write(&f, b"").unwrap();
    let manifest = p.join("sums.txt");
    fs::write(&manifest, format!("{SHA}  ../other.zip\n")).unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_downloadproof"))
        .args([
            f.to_str().unwrap(),
            "--manifest",
            manifest.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&r.stdout).contains("missing-manifest-name"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_bad_digest() {
    let r = Command::new(env!("CARGO_BIN_EXE_downloadproof"))
        .args(["PRIVATE_NONEXISTENT", "--checksum", "bad"])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(2));
    assert!(!String::from_utf8_lossy(&r.stderr).contains("PRIVATE_NONEXISTENT"));
}
#[test]
fn manifest_rules() {
    use downloadproof::{parse_bytes, resolve};
    let long = "0".repeat(128);
    let m = parse_bytes(format!("{SHA}  C:\\fixture\n{long} *fixture\n").as_bytes()).unwrap();
    assert!(resolve(&m, "fixture", "auto").is_err());
    assert!(resolve(&m, "fixture", "sha256").is_ok());
    assert!(resolve(&m, "fixture", "sha512").is_ok());
    assert!(parse_bytes(b"bad manifest").is_err());
}

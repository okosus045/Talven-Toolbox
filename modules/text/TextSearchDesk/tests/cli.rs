use std::{fs, path::PathBuf, process::Command};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "ts-cli-{}-{:?}",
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
fn cli_export() {
    let p = temp();
    fs::write(p.join("a.txt"), "needle fixture\r\nneedle\n").unwrap();
    let out = p.join("out.json");
    let r = Command::new(env!("CARGO_BIN_EXE_textsearchdesk"))
        .args([
            "search",
            p.to_str().unwrap(),
            "needle",
            "--snippets",
            "--export",
            out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let json: serde_json::Value = serde_json::from_slice(&fs::read(out).unwrap()).unwrap();
    assert_eq!(json["matches"].as_array().unwrap().len(), 2);
    assert!(!json.to_string().contains("needle"));
    assert!(String::from_utf8_lossy(&r.stdout).contains("fixture"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_invalid() {
    let r = Command::new(env!("CARGO_BIN_EXE_textsearchdesk"))
        .args(["search", "FIXTURE_PRIVATE_NONEXISTENT", "x"])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(2));
    assert!(!String::from_utf8_lossy(&r.stderr).contains("FIXTURE_PRIVATE"));
}
#[test]
fn cli_row_cap() {
    let p = temp();
    fs::write(p.join("a.txt"), "x\nx\n").unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_textsearchdesk"))
        .args(["search", p.to_str().unwrap(), "x", "--max-rows", "1"])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(1));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn local_search_behaviors() {
    use std::sync::atomic::AtomicBool;
    use textsearchdesk::{search, Limits};
    let p = temp();
    fs::create_dir(p.join("node_modules")).unwrap();
    fs::write(p.join("node_modules").join("secret.txt"), "needle").unwrap();
    fs::write(p.join("README"), "x\nneedle").unwrap();
    fs::write(p.join("scan.pdf"), "needle").unwrap();
    fs::write(p.join("password.txt"), "needle").unwrap();
    fs::write(p.join("long.txt"), "needle".repeat(400)).unwrap();
    fs::write(p.join("bad.txt"), [0, 255]).unwrap();
    let r = search(
        &p,
        "needle",
        false,
        false,
        Limits {
            file_bytes: 100,
            ..Default::default()
        },
        &AtomicBool::new(false),
    )
    .unwrap();
    assert_eq!(r.results.len(), 1);
    assert_eq!(r.results[0].line, 2);
    assert_eq!(r.results[0].path, "README");
    assert!(r.results[0].snippet.is_none());
    assert_eq!(r.skip.get("large_file"), Some(&1));
    assert_eq!(r.skip.get("excluded_name"), Some(&2));
    fs::remove_dir_all(p).unwrap();
}

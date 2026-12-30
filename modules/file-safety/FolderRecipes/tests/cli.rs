use folderrecipes::{builtin, parse_rules, plan, Report};
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "recipes-{}-{:?}",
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
fn write(p: &std::path::Path, name: &str) {
    let f = p.join(name);
    if let Some(d) = f.parent() {
        fs::create_dir_all(d).unwrap()
    }
    fs::write(f, b"FIXTURE_CONTENT").unwrap()
}
fn scan(p: &std::path::Path, rules: &str, recursive: bool) -> Report {
    plan(
        p,
        &parse_rules(rules).unwrap(),
        recursive,
        50000,
        32,
        &AtomicBool::new(false),
        |_| {},
    )
    .unwrap()
}
fn has(r: &Report, k: &str) -> bool {
    r.proposals.iter().any(|p| p.reasons.iter().any(|x| x == k))
}
#[test]
fn type_recipe_cli() {
    let p = temp();
    write(&p, "photo.JPG");
    write(&p, "paper.pdf");
    let r = Command::new(env!("CARGO_BIN_EXE_folderrecipes"))
        .args([p.to_str().unwrap(), "--recipe", "type", "--json"])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let j: serde_json::Value = serde_json::from_slice(&r.stdout).unwrap();
    let rows = j["proposals"].as_array().unwrap();
    assert!(rows.iter().any(|x| x["destination"] == "Images/photo.JPG"));
    assert!(rows
        .iter()
        .any(|x| x["destination"] == "Documents/paper.pdf"));
    assert!(!j.to_string().contains("FIXTURE_CONTENT"));
    assert!(!j.to_string().contains(p.to_str().unwrap()));
    assert!(p.join("photo.JPG").exists());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn first_match() {
    let p = temp();
    write(&p, "a.pdf");
    let r = scan(&p, "extension|.pdf|First\nglob|*|Second", false);
    assert_eq!(r.proposals[0].destination.as_deref(), Some("First/a.pdf"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn extension_recipe() {
    let p = temp();
    write(&p, "a.PDF");
    let r = plan(
        &p,
        &builtin("extension").unwrap(),
        false,
        50000,
        32,
        &AtomicBool::new(false),
        |_| {},
    )
    .unwrap();
    assert_eq!(
        r.proposals[0].destination.as_deref(),
        Some("By extension/pdf/a.PDF")
    );
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn date_recipe() {
    let p = temp();
    write(&p, "a.txt");
    let f = fs::OpenOptions::new()
        .write(true)
        .open(p.join("a.txt"))
        .unwrap();
    f.set_times(
        fs::FileTimes::new()
            .set_modified(std::time::UNIX_EPOCH + std::time::Duration::from_secs(1735689600)),
    )
    .unwrap();
    drop(f);
    let r = scan(&p, "date|2025|Archive/{year}/{month}", false);
    assert_eq!(
        r.proposals[0].destination.as_deref(),
        Some("Archive/2025/01/a.txt")
    );
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn unmatched() {
    let p = temp();
    write(&p, "a.jpg");
    let r = scan(&p, "extension|.pdf|Docs", false);
    assert_eq!(r.proposals[0].status, "unmatched");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn occupancy_nested() {
    let p = temp();
    write(&p, "a.pdf");
    write(&p, "Docs/a.pdf");
    let r = scan(&p, "glob|*|Docs", false);
    assert!(has(&r, "destination-occupied"));
    assert_eq!(r.proposals.len(), 1);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn already_in_place() {
    let p = temp();
    write(&p, "Docs/a.pdf");
    let r = scan(&p, "glob|*|Docs", true);
    assert_eq!(r.proposals[0].status, "already-in-place");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn duplicate_basename() {
    let p = temp();
    write(&p, "one/a.pdf");
    write(&p, "two/a.pdf");
    let r = scan(&p, "glob|*|Docs", true);
    assert!(has(&r, "multiple-sources-same-destination"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn parent_file_blocked() {
    let p = temp();
    write(&p, "a.pdf");
    write(&p, "Docs");
    let r = scan(&p, "extension|.pdf|Docs", false);
    assert!(has(&r, "destination-parent-blocked"));
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn link_parent_blocked() {
    let p = temp();
    write(&p, "a.pdf");
    fs::create_dir(p.join("other")).unwrap();
    std::os::unix::fs::symlink(p.join("other"), p.join("Docs")).unwrap();
    let r = scan(&p, "extension|.pdf|Docs", false);
    assert!(has(&r, "destination-parent-blocked"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn planned_parent() {
    let p = temp();
    write(&p, "a");
    write(&p, "b");
    let r = scan(&p, "glob|a|Group\nglob|b|Group/a", false);
    assert!(has(&r, "planned-parent-is-file"));
    assert!(has(&r, "planned-file-is-parent"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn invalid_templates() {
    for f in [
        "../escape",
        "/absolute",
        "C:/private",
        "{unknown}",
        "CON",
        "a//b",
        "x/{year",
    ] {
        assert!(parse_rules(&format!("glob|*|{f}")).is_err(), "{f}");
    }
}
#[test]
fn invalid_globs() {
    for g in ["../x", "/x", "C:/x", "a\\b"] {
        assert!(parse_rules(&format!("glob|{g}|Docs")).is_err())
    }
    assert!(parse_rules("date|2025-02-30|Docs").is_err());
    assert!(parse_rules("extension|bad|Docs").is_err());
}
#[test]
fn incomplete_unknown() {
    let p = temp();
    write(&p, "a.pdf");
    fs::create_dir(p.join("sub")).unwrap();
    let rules = parse_rules("glob|*|Docs").unwrap();
    let r = plan(&p, &rules, false, 50000, 1, &AtomicBool::new(false), |_| {}).unwrap();
    assert!(!r.inventory_complete);
    assert!(has(&r, "inventory-incomplete"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn no_overwrite() {
    let p = temp();
    write(&p, "a.pdf");
    let r = scan(&p, "glob|*|Docs", false);
    let f = p.join("report.json");
    folderrecipes::save(&f, &r).unwrap();
    let orig = fs::read(&f).unwrap();
    assert!(folderrecipes::save(&f, &r).is_err());
    assert_eq!(fs::read(&f).unwrap(), orig);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cancel() {
    let p = temp();
    let rules = builtin("type").unwrap();
    assert!(plan(&p, &rules, false, 50000, 32, &AtomicBool::new(true), |_| {}).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_custom_rules() {
    let p = temp();
    let folder = p.join("files");
    fs::create_dir(&folder).unwrap();
    write(&folder, "a.pdf");
    let f = p.join("recipe.txt");
    fs::write(&f, "extension|.pdf|Docs").unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_folderrecipes"))
        .args([
            folder.to_str().unwrap(),
            "--rules",
            f.to_str().unwrap(),
            "--json",
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    assert!(String::from_utf8_lossy(&r.stdout).contains("Docs/a.pdf"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn planned_parent_spellings() {
    let p = temp();
    write(&p, "a");
    write(&p, "b");
    let r = scan(&p, "glob|a|Docs\nglob|b|docs", false);
    assert!(has(&r, "planned-portable-parent-name-collision"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn portable_destination_collision() {
    let p = temp();
    write(&p, "A.pdf");
    write(&p, "Docs/a.pdf");
    let r = scan(&p, "glob|*|Docs", false);
    assert!(has(&r, "portable-name-collision"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn nested_glob() {
    let p = temp();
    write(&p, "Screenshots/sub/a.png");
    let r = scan(&p, "glob|screenshots/*|Images", true);
    assert_eq!(r.proposals[0].destination.as_deref(), Some("Images/a.png"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn rule_size_bound() {
    let p = temp();
    let f = p.join("rules");
    fs::write(&f, vec![b'x'; 65537]).unwrap();
    assert!(folderrecipes::load_rules(&f).is_err());
    fs::remove_dir_all(p).unwrap();
}

use renameplan::{plan, Options, Report};
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "rename-{}-{:?}",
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
fn scan(p: &std::path::Path, o: Options) -> Report {
    plan(p, &o, &AtomicBool::new(false), |_| {}).unwrap()
}
fn slug() -> Options {
    Options {
        mode: "slug".into(),
        ..Default::default()
    }
}
fn has(r: &Report, k: &str) -> bool {
    r.rows.iter().flat_map(|x| &x.issues).any(|x| x.code == k)
}
#[test]
fn slug_cli_reverse() {
    let p = temp();
    let input = p.join("Мой файл 2026!.TXT");
    fs::write(&input, b"FIXTURE_CONTENT").unwrap();
    let out = p.parent().unwrap().join(format!(
        "rename-report-{}-{:?}.json",
        std::process::id(),
        std::thread::current().id()
    ));
    let r = Command::new(env!("CARGO_BIN_EXE_renameplan"))
        .args([
            "--folder",
            p.to_str().unwrap(),
            "--mode",
            "slug",
            "--report",
            out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let j: serde_json::Value = serde_json::from_slice(&fs::read(&out).unwrap()).unwrap();
    assert_eq!(j["rows"][0]["proposed"], "мой-файл-2026.TXT");
    assert_eq!(j["reverse_preview"][0]["proposed"], "Мой файл 2026!.TXT");
    assert!(j["preview_only"].as_bool().unwrap());
    assert!(!j.to_string().contains("FIXTURE_CONTENT"));
    assert!(input.exists());
    fs::remove_file(out).unwrap();
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn reserved_name() {
    for n in ["CON.txt", "NUL", "COM¹.txt", "LPT9", "CONIN$"] {
        assert!(renameplan::check_name(n)
            .iter()
            .any(|i| i.code == "reserved-windows-name"))
    }
    assert!(renameplan::check_name("bad?.txt")
        .iter()
        .any(|i| i.code == "invalid-windows-character"));
    assert!(renameplan::check_name("a.")
        .iter()
        .any(|i| i.code == "trailing-space-dot"));
}
#[test]
fn component_limits() {
    assert!(renameplan::check_name(&"😀".repeat(130))
        .iter()
        .any(|i| i.code == "windows-component-length"));
    assert!(renameplan::check_name(&"é".repeat(130))
        .iter()
        .any(|i| i.code == "unix-component-length"));
}
#[test]
fn existing_directory() {
    let p = temp();
    fs::write(p.join("My file.txt"), b"x").unwrap();
    fs::create_dir(p.join("my-file.txt")).unwrap();
    let r = scan(&p, slug());
    assert!(has(&r, "existing-destination"));
    assert!(!r.collision_free_preview);
    assert!(r.reverse_preview.is_empty());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn planned_collision() {
    let p = temp();
    fs::write(p.join("A!.txt"), b"x").unwrap();
    fs::write(p.join("A#.txt"), b"y").unwrap();
    let r = scan(&p, slug());
    assert!(has(&r, "planned-collision"));
    assert_eq!(r.counts.get("blocked"), Some(&2));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn case_only() {
    let p = temp();
    fs::write(p.join("HELLO.TXT"), b"x").unwrap();
    let r = scan(
        &p,
        Options {
            mode: "lowercase".into(),
            ..Default::default()
        },
    );
    assert!(has(&r, "spelling-only"));
    assert!(r.collision_free_preview);
    assert_eq!(r.rows[0].proposed, "hello.TXT");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn deterministic_number() {
    let p = temp();
    fs::write(p.join("z.jpg"), b"x").unwrap();
    fs::write(p.join("a.jpg"), b"x").unwrap();
    let r = scan(
        &p,
        Options {
            mode: "date-number".into(),
            forced_date: Some("2026-01-01".into()),
            start: 7,
            ..Default::default()
        },
    );
    assert_eq!(r.rows[0].original, "a.jpg");
    assert_eq!(r.rows[0].proposed, "2026-01-01-007.jpg");
    assert_eq!(r.rows[1].proposed, "2026-01-01-008.jpg");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn template_restrictions() {
    let p = temp();
    fs::write(p.join("a.txt"), b"x").unwrap();
    for template in ["{name.__class__}", "{n:999d}", "{ext!r}", "{bad}", "{name"] {
        assert!(plan(
            &p,
            &Options {
                mode: "pattern".into(),
                pattern: template.into(),
                ..Default::default()
            },
            &AtomicBool::new(false),
            |_| {}
        )
        .is_err());
    }
    let r = scan(
        &p,
        Options {
            mode: "pattern".into(),
            pattern: "../{name}".into(),
            ..Default::default()
        },
    );
    assert!(!r.collision_free_preview);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn reserved_template() {
    let p = temp();
    fs::write(p.join("a.txt"), b"x").unwrap();
    let r = scan(
        &p,
        Options {
            mode: "pattern".into(),
            pattern: "CON{ext}".into(),
            ..Default::default()
        },
    );
    assert!(has(&r, "reserved-windows-name"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn hidden_recursive_selection() {
    let p = temp();
    fs::create_dir(p.join("sub")).unwrap();
    fs::write(p.join("sub").join("b.txt"), b"x").unwrap();
    fs::write(p.join(".hidden.txt"), b"x").unwrap();
    fs::write(p.join("a.jpg"), b"x").unwrap();
    let o = Options {
        selection: "*.txt".into(),
        ..Default::default()
    };
    assert!(scan(&p, o.clone()).rows.is_empty());
    let r = scan(
        &p,
        Options {
            recursive: true,
            ..o.clone()
        },
    );
    assert_eq!(r.rows.len(), 1);
    let r = scan(
        &p,
        Options {
            recursive: true,
            include_hidden: true,
            ..o
        },
    );
    assert_eq!(r.rows.len(), 2);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn unselected_destination() {
    let p = temp();
    fs::write(p.join("A B.jpg"), b"x").unwrap();
    fs::write(p.join("a-b.jpg"), b"x").unwrap();
    let r = scan(
        &p,
        Options {
            selection: "A*".into(),
            ..slug()
        },
    );
    assert!(has(&r, "existing-destination"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cap_and_cancel() {
    let p = temp();
    fs::write(p.join("a"), b"x").unwrap();
    fs::write(p.join("b"), b"x").unwrap();
    let r = scan(
        &p,
        Options {
            limit: 1,
            ..Default::default()
        },
    );
    assert!(!r.collision_free_preview);
    assert!(r.reverse_preview.is_empty());
    assert!(plan(&p, &Options::default(), &AtomicBool::new(true), |_| {}).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn new_output_outside() {
    let p = temp();
    fs::write(p.join("a"), b"x").unwrap();
    let r = scan(&p, Options::default());
    assert!(renameplan::save(&p, &p.join("report.json"), &r).is_err());
    assert!(renameplan::save(&p, &p.join("a"), &r).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn empty_not_safe() {
    let p = temp();
    assert!(!scan(&p, Options::default()).collision_free_preview);
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn link_occupancy() {
    let p = temp();
    fs::write(p.join("A B"), b"x").unwrap();
    std::os::unix::fs::symlink(p.join("A B"), p.join("a-b")).unwrap();
    let r = scan(&p, slug());
    assert!(has(&r, "existing-destination"));
    assert_eq!(r.rows.len(), 1);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn fixed_date_validation() {
    let p = temp();
    assert!(plan(
        &p,
        &Options {
            forced_date: Some("2026-02-30".into()),
            ..Default::default()
        },
        &AtomicBool::new(false),
        |_| {}
    )
    .is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn blocked_cli_exit() {
    let p = temp();
    fs::write(p.join("a.txt"), b"x").unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_renameplan"))
        .args([
            "--folder",
            p.to_str().unwrap(),
            "--mode",
            "pattern",
            "--pattern",
            "NUL{ext}",
        ])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(1));
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn parent_collision() {
    let p = temp();
    fs::create_dir(p.join("Docs")).unwrap();
    if fs::create_dir(p.join("docs")).is_ok() {
        fs::write(p.join("Docs/a.txt"), b"x").unwrap();
        let r = scan(
            &p,
            Options {
                recursive: true,
                ..Default::default()
            },
        );
        assert!(has(&r, "parent-collision"));
    }
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn normalized_stem() {
    let p = temp();
    fs::write(p.join("  A\u{301}  name  .txt"), b"x").unwrap();
    let r = scan(&p, Options::default());
    assert_eq!(r.rows[0].proposed, "Á name.txt");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn unicode_key() {
    assert_eq!(
        renameplan::local::key("CAFÉ.txt"),
        renameplan::local::key("Cafe\u{301}.TXT")
    );
}
#[test]
fn mtime_date() {
    let p = temp();
    let q = p.join("a.jpg");
    fs::write(&q, b"x").unwrap();
    let f = fs::OpenOptions::new().write(true).open(&q).unwrap();
    f.set_times(
        fs::FileTimes::new()
            .set_modified(std::time::UNIX_EPOCH + std::time::Duration::from_secs(1735689600)),
    )
    .unwrap();
    drop(f);
    let r = scan(
        &p,
        Options {
            mode: "date-number".into(),
            ..Default::default()
        },
    );
    assert_eq!(r.rows[0].proposed, "2025-01-01-001.jpg");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn outside_existing_refused() {
    let p = temp();
    fs::write(p.join("a"), b"x").unwrap();
    let r = scan(&p, Options::default());
    let f = p.parent().unwrap().join(format!(
        "rename-existing-{}-{:?}.json",
        std::process::id(),
        std::thread::current().id()
    ));
    fs::write(&f, b"original").unwrap();
    assert!(renameplan::save(&p, &f, &r).is_err());
    assert_eq!(fs::read(&f).unwrap(), b"original");
    fs::remove_file(f).unwrap();
    fs::remove_dir_all(p).unwrap();
}

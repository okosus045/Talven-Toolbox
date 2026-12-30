use pathcheck::{audit, audit_names, units};
use std::{fs, path::PathBuf, process::Command, sync::atomic::AtomicBool};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "pathcheck-{}-{:?}",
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
fn names(xs: &[&str]) -> Vec<String> {
    xs.iter().map(|x| x.to_string()).collect()
}
#[test]
fn device_and_invalid() {
    let (r, _) = audit_names(
        &names(&["CON.txt", "nul", "bad?.txt", "trailing."]),
        &[],
        12,
    );
    for k in [
        "WINDOWS_DEVICE_NAME",
        "WINDOWS_INVALID_CHAR",
        "WINDOWS_TRAILING",
    ] {
        assert!(r.iter().any(|f| f.kind == k));
    }
    assert!(r
        .iter()
        .any(|f| f.path == "CON.txt" && f.suggested_name.as_deref() == Some("_CON.txt")));
}
#[test]
fn name_collision() {
    let (r, n) = audit_names(&names(&["A.txt", "a.txt", "a_2.txt"]), &[], 12);
    assert_eq!(n, 1);
    let suggestion = r
        .iter()
        .find(|f| f.path == "a.txt" && f.kind == "CASE_COLLISION")
        .unwrap()
        .suggested_name
        .as_deref()
        .unwrap();
    assert_ne!(suggestion.to_lowercase(), "a_2.txt");
}
#[test]
fn nfc() {
    let (r, n) = audit_names(&names(&["é.txt", "e\u{301}.txt"]), &[], 12);
    assert_eq!(n, 1);
    assert!(r.iter().any(|f| f.kind == "NFC_COLLISION"));
    assert!(r.iter().any(|f| f.kind == "NON_NFC"));
}
#[test]
fn lengths() {
    let n = "😀".repeat(130);
    assert_eq!(units(&n), 260);
    let (r, _) = audit_names(&[n], &[], 12);
    for k in [
        "WINDOWS_COMPONENT_LENGTH",
        "UTF8_COMPONENT_LENGTH",
        "WINDOWS_LEGACY_LENGTH",
    ] {
        assert!(r.iter().any(|x| x.kind == k));
    }
    let s = r[0].suggested_name.as_ref().unwrap();
    assert!(s.len() <= 255 && units(s) <= 247);
}
#[test]
fn impossible_prefix() {
    let (r, _) = audit_names(&names(&["bad?.txt"]), &["parent".into()], 259);
    assert!(r.iter().all(|f| f.suggested_name.is_none()));
}
#[test]
fn scan_cli_privacy() {
    let p = temp();
    fs::create_dir(p.join("sub")).unwrap();
    fs::write(p.join("sub").join("fixture.txt"), b"FIXTURE_SECRET_CONTENT").unwrap();
    let r = Command::new(env!("CARGO_BIN_EXE_pathcheck"))
        .args([p.to_str().unwrap(), "--json"])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let json: serde_json::Value = serde_json::from_slice(&r.stdout).unwrap();
    assert_eq!(json["files"], 1);
    assert_eq!(json["directories"], 1);
    assert!(!String::from_utf8_lossy(&r.stdout).contains("FIXTURE_SECRET_CONTENT"));
    assert!(!String::from_utf8_lossy(&r.stdout).contains(p.to_str().unwrap()));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cancel_and_cap() {
    let p = temp();
    fs::write(p.join("a"), b"x").unwrap();
    fs::write(p.join("b"), b"x").unwrap();
    assert!(
        audit(&p, 12, 100, 64, &AtomicBool::new(true), |_| {})
            .unwrap()
            .cancelled
    );
    assert!(
        audit(&p, 12, 1, 64, &AtomicBool::new(false), |_| {})
            .unwrap()
            .truncated
    );
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn export_new() {
    let p = temp();
    let r = audit(&p, 12, 100, 64, &AtomicBool::new(false), |_| {}).unwrap();
    let f = p.join("out.json");
    pathcheck::save(&r, &f).unwrap();
    assert!(pathcheck::save(&r, &f).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn link_and_nonunicode() {
    use std::os::unix::{ffi::OsStringExt, fs::symlink};
    let p = temp();
    fs::write(p.join("a"), b"x").unwrap();
    symlink(p.join("a"), p.join("link")).unwrap();
    fs::write(p.join(std::ffi::OsString::from_vec(vec![0xff])), b"x").unwrap();
    let r = audit(&p, 12, 100, 64, &AtomicBool::new(false), |_| {}).unwrap();
    assert_eq!(r.excluded, 2);
    assert!(r.findings.iter().any(|x| x.kind == "NON_UNICODE_NAME"));
    assert!(r.findings.iter().any(|x| x.kind == "LINK_OR_REPARSE"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn invisible_name() {
    let (r, _) = audit_names(&names(&["safe\u{202e}name.txt"]), &[], 12);
    let f = r.iter().find(|f| f.kind == "INVISIBLE_FORMAT").unwrap();
    assert!(!f.path.contains('\u{202e}'));
    assert!(!f.suggested_name.as_ref().unwrap().contains('\u{202e}'));
}
#[test]
fn device_variants() {
    let (r, _) = audit_names(
        &names(&[
            "CON",
            "NUL.png",
            "LPT9.txt",
            "COM¹",
            "CONIN$",
            "AUX.txt",
            "COM10",
            "LPT0",
            "CONTRACT.txt",
            ".NUL",
        ]),
        &[],
        12,
    );
    for n in ["CON", "NUL.png", "LPT9.txt", "COM¹", "CONIN$", "AUX.txt"] {
        assert!(r
            .iter()
            .any(|f| f.path == n && f.kind == "WINDOWS_DEVICE_NAME"));
    }
    for n in ["COM10", "LPT0", "CONTRACT.txt", ".NUL"] {
        assert!(!r
            .iter()
            .any(|f| f.path == n && f.kind == "WINDOWS_DEVICE_NAME"));
    }
}
#[test]
fn trailing_collision() {
    let (r, c) = audit_names(&names(&["photo", "photo."]), &[], 12);
    assert_eq!(c, 1);
    assert_eq!(
        r.iter().filter(|x| x.kind == "PORTABLE_COLLISION").count(),
        2
    );
    assert!(r
        .iter()
        .any(|x| x.path == "photo." && x.suggested_name.as_deref() != Some("photo")));
}
#[test]
fn normalized_suggestion() {
    let (r, _) = audit_names(&names(&["cafe\u{301}.txt"]), &[], 12);
    assert_eq!(r[0].suggested_name.as_deref(), Some("café.txt"));
}
#[test]
fn sanitized_collisions() {
    let (r, _) = audit_names(
        &names(&["bad?name.txt", "bad*name.txt", "bad_name.txt"]),
        &[],
        12,
    );
    let distinct = r
        .iter()
        .filter_map(|x| x.suggested_name.clone())
        .collect::<std::collections::BTreeSet<_>>();
    assert_eq!(distinct.len(), 2);
    assert!(!distinct.contains("bad_name.txt"));
}
#[test]
fn prefix_shorten() {
    let (r, _) = audit_names(
        &names(&["abcdefghijklmnopqrstuvwxyz.txt"]),
        &["a".repeat(230)],
        20,
    );
    let x = r
        .iter()
        .find(|f| f.kind == "WINDOWS_LEGACY_LENGTH")
        .unwrap();
    assert!(20 + 230 + 1 + units(x.suggested_name.as_ref().unwrap()) <= 259);
}
#[test]
fn bounded_related() {
    let n = (0..20)
        .map(|i| format!("name{}", ".".repeat(i)))
        .collect::<Vec<_>>();
    let (r, c) = audit_names(&n, &[], 12);
    assert_eq!(c, 1);
    assert!(r.iter().all(|f| f.related.len() <= 16));
}
#[test]
fn depth_limit() {
    let p = temp();
    fs::create_dir_all(p.join("one/two")).unwrap();
    fs::write(p.join("one/two/file"), b"x").unwrap();
    let r = audit(&p, 12, 100, 1, &AtomicBool::new(false), |_| {}).unwrap();
    assert_eq!(r.files, 0);
    assert!(r.findings.iter().any(|x| x.kind == "DEPTH_LIMIT"));
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn special_fifo() {
    use std::os::unix::ffi::OsStrExt;
    let p = temp();
    let q = p.join("pipe");
    let c = std::ffi::CString::new(q.as_os_str().as_bytes()).unwrap();
    assert_eq!(unsafe { libc::mkfifo(c.as_ptr(), 0o600) }, 0);
    let r = audit(&p, 12, 100, 64, &AtomicBool::new(false), |_| {}).unwrap();
    assert!(r.findings.iter().any(|x| x.kind == "SPECIAL_ENTRY"));
    fs::remove_dir_all(p).unwrap();
}

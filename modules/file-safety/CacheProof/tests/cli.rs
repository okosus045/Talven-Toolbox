use cacheproof::{inventory, Inventory};
use std::{
    fs,
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicBool, Ordering},
};
fn temp() -> PathBuf {
    let p = std::env::temp_dir().join(format!(
        "cache-{}-{:?}",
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
fn write(p: &std::path::Path, n: &str, data: &[u8]) {
    let f = p.join(n);
    if let Some(d) = f.parent() {
        fs::create_dir_all(d).unwrap()
    }
    fs::write(f, data).unwrap()
}
fn scan(p: &std::path::Path) -> Inventory {
    inventory(p, 200000, &AtomicBool::new(false), |_| {}).unwrap()
}
#[test]
fn node_manifest_lock() {
    let p = temp();
    write(&p, "package.json", b"FIXTURE_SECRET_CONTENT");
    write(&p, "package-lock.json", b"x");
    write(&p, "node_modules/pkg/file", b"fixture");
    let r = scan(&p);
    assert_eq!(r.candidates.len(), 1);
    let c = &r.candidates[0];
    assert_eq!(c.evidence, "MANIFEST + LOCK");
    assert_eq!(c.size_bytes, 7);
    assert_eq!(c.regeneration, "UNKNOWN — not attempted");
    assert_eq!(c.downloadable, "UNKNOWN — no network verification");
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("FIXTURE_SECRET_CONTENT"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn manifest_only() {
    let p = temp();
    write(&p, "package.json", b"x");
    write(&p, "node_modules/a", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "MANIFEST");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn name_only() {
    let p = temp();
    write(&p, "node_modules/a", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "NAME ONLY");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn generic_excluded() {
    let p = temp();
    for d in ["build", "target", "dist", "bin", "obj"] {
        write(&p, &format!("{d}/a"), b"x")
    }
    assert!(scan(&p).candidates.is_empty());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn gradle() {
    let p = temp();
    write(&p, "build.gradle", b"x");
    write(&p, ".gradle/a", b"x");
    let r = scan(&p);
    assert_eq!(r.candidates[0].kind, "Gradle project cache");
    assert_eq!(r.candidates[0].evidence, "MANIFEST");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn rust() {
    let p = temp();
    write(&p, "Cargo.toml", b"x");
    write(&p, "Cargo.lock", b"x");
    write(&p, "target/a", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "MANIFEST + LOCK");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn dotnet() {
    let p = temp();
    write(&p, "project.csproj", b"x");
    write(&p, "packages.lock.json", b"x");
    write(&p, "bin/a", b"x");
    let r = scan(&p);
    assert_eq!(r.candidates[0].kind, ".NET output");
    assert_eq!(r.candidates[0].evidence, "MANIFEST + LOCK");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn python_env() {
    let p = temp();
    write(&p, "pyproject.toml", b"x");
    write(&p, "uv.lock", b"x");
    write(&p, ".venv/pyvenv.cfg", b"x");
    let r = scan(&p);
    assert_eq!(r.candidates[0].evidence, "MANIFEST + LOCK");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn pycache() {
    let p = temp();
    write(&p, "__pycache__/file.pyc", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "KNOWN CACHE");
    write(&p, "__pycache__/manual.txt", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "NAME ONLY");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn ancestor_limit() {
    let p = temp();
    write(&p, "package.json", b"x");
    write(&p, "a/b/c/d/node_modules/file", b"x");
    assert_eq!(scan(&p).candidates[0].evidence, "NAME ONLY");
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn no_nested_double_count() {
    let p = temp();
    write(&p, "node_modules/pkg/node_modules/file", b"fixture");
    let r = scan(&p);
    assert_eq!(r.candidates.len(), 1);
    assert_eq!(r.candidates[0].size_bytes, 7);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn skip_credentials() {
    let p = temp();
    write(&p, ".ssh/node_modules/file", b"x");
    write(&p, "node_modules/.env", b"FIXTURE_SECRET_CONTENT");
    write(&p, "node_modules/file", b"x");
    let r = scan(&p);
    assert_eq!(r.candidates.len(), 1);
    assert_eq!(r.candidates[0].size_bytes, 1);
    assert!(!r.candidates[0].complete);
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("FIXTURE_SECRET_CONTENT"));
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn links_hardlinks() {
    let p = temp();
    write(&p, "node_modules/a", b"x");
    fs::hard_link(p.join("node_modules/a"), p.join("node_modules/b")).unwrap();
    std::os::unix::fs::symlink(p.join("node_modules/a"), p.join("node_modules/link")).unwrap();
    let r = scan(&p);
    assert_eq!(r.candidates[0].size_bytes, 2);
    assert_eq!(r.candidates[0].hardlink_count, 2);
    assert!(!r.candidates[0].complete);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cancel_limit() {
    let p = temp();
    write(&p, "node_modules/a", b"x");
    let c = AtomicBool::new(true);
    assert!(inventory(&p, 200000, &c, |_| {}).unwrap().cancelled);
    assert!(
        inventory(&p, 1, &AtomicBool::new(false), |_| {})
            .unwrap()
            .truncated
    );
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn progress() {
    let p = temp();
    for i in 0..120 {
        write(&p, &format!("node_modules/f{i}"), b"x")
    }
    let c = AtomicBool::new(false);
    let mut called = 0;
    let r = inventory(&p, 200000, &c, |n| {
        called = n;
        c.store(true, Ordering::Relaxed)
    })
    .unwrap();
    assert!(r.cancelled);
    assert!(called >= 100);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cli_json_redaction() {
    let p = temp();
    write(&p, "node_modules/a", b"x");
    let out = p.join("r.json");
    let r = Command::new(env!("CARGO_BIN_EXE_cacheproof"))
        .args([
            p.to_str().unwrap(),
            "--json",
            "--output",
            out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(r.status.success(), "{:?}", r.stderr);
    let j = fs::read_to_string(&out).unwrap();
    assert!(!j.contains(p.to_str().unwrap()));
    assert!(j.contains("UNKNOWN"));
    let r = Command::new(env!("CARGO_BIN_EXE_cacheproof"))
        .args([p.to_str().unwrap(), "--output", out.to_str().unwrap()])
        .output()
        .unwrap();
    assert_eq!(r.status.code(), Some(2));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn root_restricted() {
    let p = temp();
    let root = p.join(".git");
    fs::create_dir(&root).unwrap();
    assert!(inventory(&root, 100, &AtomicBool::new(false), |_| {}).is_err());
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn cmake_and_dart() {
    let p = temp();
    write(&p, "c/CMakeLists.txt", b"x");
    write(&p, "c/build/CMakeCache.txt", b"x");
    write(&p, "d/pubspec.yaml", b"x");
    write(&p, "d/pubspec.lock", b"x");
    write(&p, "d/.dart_tool/a", b"x");
    let r = scan(&p);
    assert!(r.candidates.iter().any(|c| c.kind == "CMake build output"));
    assert!(r
        .candidates
        .iter()
        .any(|c| c.kind == "Dart/Flutter generated state" && c.evidence == "MANIFEST + LOCK"));
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn maven_and_framework() {
    let p = temp();
    write(&p, "m/pom.xml", b"x");
    write(&p, "m/target/a", b"x");
    write(&p, "j/package.json", b"x");
    write(&p, "j/yarn.lock", b"x");
    write(&p, "j/.next/a", b"x");
    let r = scan(&p);
    assert!(r.candidates.iter().any(|c| c.kind == "Maven build output"));
    assert!(r
        .candidates
        .iter()
        .any(|c| c.kind == "Framework build cache" && c.evidence == "MANIFEST + LOCK"));
    fs::remove_dir_all(p).unwrap();
}
#[cfg(unix)]
#[test]
fn special_fifo_never_read() {
    use std::os::unix::ffi::OsStrExt;
    let p = temp();
    let q = p.join("node_modules");
    fs::create_dir(&q).unwrap();
    let f = q.join("pipe");
    let c = std::ffi::CString::new(f.as_os_str().as_bytes()).unwrap();
    assert_eq!(unsafe { libc::mkfifo(c.as_ptr(), 0o600) }, 0);
    let r = scan(&p);
    assert!(!r.candidates[0].complete);
    assert_eq!(r.candidates[0].file_count, 0);
    fs::remove_dir_all(p).unwrap();
}
#[test]
fn human_size_display() {
    assert_eq!(cacheproof::human_size(0), "0 B");
    assert_eq!(cacheproof::human_size(1024), "1.0 KiB");
    assert_eq!(cacheproof::human_size(1024 * 1024), "1.0 MiB");
}

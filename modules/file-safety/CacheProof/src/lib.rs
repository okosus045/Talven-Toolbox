pub mod fileguard;
pub mod local;
use serde::Serialize;
use std::{
    collections::BTreeSet,
    fs,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
#[derive(Clone, Debug, Serialize)]
pub struct Candidate {
    pub path: String,
    pub kind: String,
    pub evidence: String,
    pub manifest_paths: Vec<String>,
    pub prerequisites: Vec<String>,
    pub regeneration: String,
    pub downloadable: String,
    pub size_bytes: u128,
    pub file_count: usize,
    pub skipped: usize,
    pub hardlink_count: usize,
    pub complete: bool,
    pub warnings: Vec<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Inventory {
    pub root: String,
    pub candidates: Vec<Candidate>,
    pub visited: usize,
    pub skipped: usize,
    pub truncated: bool,
    pub cancelled: bool,
}
fn fold(s: &str) -> String {
    s.case_fold().collect()
}
fn cache_sensitive(n: &str) -> bool {
    let n = fold(n);
    n == ".env"
        || n.starts_with(".env.")
        || [".pem", ".key", ".pfx", ".p12", ".kdbx", ".ppk"]
            .iter()
            .any(|e| n.ends_with(e))
        || n.split(|c: char| !c.is_ascii_alphanumeric()).any(|x| {
            matches!(
                x,
                "password"
                    | "passwords"
                    | "secret"
                    | "secrets"
                    | "credential"
                    | "credentials"
                    | "token"
                    | "tokens"
            )
        })
        || [
            "github_pat_",
            "ghp_",
            "gho_",
            "ghu_",
            "ghs_",
            "ghr_",
            "api_key",
            "api-key",
            "sk-",
        ]
        .iter()
        .any(|x| n.contains(x))
}
fn skip_name(n: &str) -> bool {
    let n = fold(n);
    ".git .hg .svn .ssh .gnupg .aws .azure .kube .config appdata windows $recycle.bin .password-store".split_whitespace().any(|s|s==n)||n=="system volume information"||cache_sensitive(&n)
}
fn restricted_root(n: &str) -> bool {
    let n = fold(n);
    matches!(
        n.as_str(),
        ".ssh"
            | ".gnupg"
            | ".aws"
            | ".azure"
            | ".kube"
            | ".git"
            | ".hg"
            | ".svn"
            | ".password-store"
    ) || cache_sensitive(&n)
}
fn candidate_name(n: &str) -> bool {
    "node_modules .venv venv __pycache__ .pytest_cache .mypy_cache .ruff_cache .tox .nox .gradle target build dist bin obj .dart_tool .next .nuxt .svelte-kit .turbo .parcel-cache cmake-build-debug cmake-build-release".split_whitespace().any(|x|x==n)
}
fn regular(path: &Path) -> bool {
    fs::symlink_metadata(path)
        .is_ok_and(|m| m.is_file() && !fileguard::linked(&m) && !local::offline(&m))
}
fn rel(root: &Path, p: &Path) -> String {
    local::relative(root, p)
        .map(|s| {
            if s.is_empty() {
                ".".into()
            } else {
                local::display(&s)
            }
        })
        .unwrap_or_else(|| "[unrepresentable name]".into())
}
fn classify(path: &Path, root: &Path) -> Option<Candidate> {
    let n = fold(path.file_name()?.to_str()?);
    if !candidate_name(&n) {
        return None;
    }
    let mut manifests = BTreeSet::new();
    let ancestors = if path == root {
        vec![]
    } else {
        path.ancestors()
            .skip(1)
            .take_while(|p| p.starts_with(root))
            .take(4)
            .collect::<Vec<_>>()
    };
    let mut lookup = |names: &[&str], include: bool| -> bool {
        let mut found = false;
        for parent in ancestors
            .iter()
            .copied()
            .chain(if include { Some(path) } else { None })
        {
            if fileguard::ordinary_tree(parent).is_err() {
                continue;
            }
            for name in names {
                let p = parent.join(name);
                if regular(&p) {
                    manifests.insert(rel(root, &p));
                    found = true
                }
            }
        }
        found
    };
    let kind: String;
    let mut evidence = "NAME ONLY";
    let prereq: Vec<String>;
    let mut caution = vec![
        "Directory name and manifest presence do not prove every contained file is regenerable."
            .into(),
    ];
    match n.as_str() {
        "node_modules" => {
            kind = "JavaScript dependencies".into();
            let package = lookup(&["package.json"], false);
            let lock = lookup(
                &[
                    "package-lock.json",
                    "npm-shrinkwrap.json",
                    "pnpm-lock.yaml",
                    "yarn.lock",
                    "bun.lock",
                    "bun.lockb",
                ],
                false,
            );
            if package && lock {
                evidence = "MANIFEST + LOCK";
                prereq=vec!["Matching package manager/toolchain, intact project sources and lockfile.".into(),"Registry/private dependency access or complete trusted offline cache; documented locked procedure.".into()]
            } else if package {
                evidence = "MANIFEST";
                prereq=vec!["Project package.json and package manager; dependencies may resolve differently.".into()]
            } else {
                prereq = vec![
                    "Locate the package manifest and lockfile before considering removal.".into(),
                ]
            }
            caution.push("Locally modified or linked dependencies and install-script outputs may not be recoverable.".into());
        }
        ".venv" | "venv" | ".tox" | ".nox" => {
            kind = "Python environment".into();
            let config = lookup(&["pyvenv.cfg"], true);
            let project = lookup(
                &[
                    "pyproject.toml",
                    "requirements.txt",
                    "setup.py",
                    "tox.ini",
                    "noxfile.py",
                    "Pipfile",
                ],
                false,
            );
            let lock = lookup(
                &["uv.lock", "poetry.lock", "Pipfile.lock", "pdm.lock"],
                false,
            );
            if (config || matches!(n.as_str(), ".tox" | ".nox")) && project && lock {
                evidence = "MANIFEST + LOCK"
            } else if config || project {
                evidence = "MANIFEST"
            }
            prereq = vec![
                "Exact Python version and dependencies, compatible wheels or required compiler."
                    .into(),
                "Declared environment recipe and package index/offline artifacts.".into(),
            ];
            caution.push("Manually installed packages may be absent from lockfiles.".into());
        }
        "__pycache__" => {
            kind = "Python bytecode cache".into();
            evidence = "KNOWN CACHE";
            prereq = vec!["Matching Python source modules and compatible interpreter.".into()];
            caution
                .push("Sourceless distributions may intentionally contain bytecode only.".into());
        }
        ".pytest_cache" | ".mypy_cache" | ".ruff_cache" => {
            kind = "Python tool cache".into();
            evidence = "KNOWN CACHE";
            lookup(
                &[
                    "pyproject.toml",
                    "pytest.ini",
                    "mypy.ini",
                    "ruff.toml",
                    ".ruff.toml",
                ],
                false,
            );
            prereq = vec!["Original sources and matching tool version/configuration.".into()];
        }
        ".gradle" => {
            kind = "Gradle project cache".into();
            if lookup(
                &[
                    "build.gradle",
                    "build.gradle.kts",
                    "settings.gradle",
                    "settings.gradle.kts",
                ],
                false,
            ) {
                evidence = "MANIFEST"
            }
            prereq=vec!["Sources/build scripts, matching Gradle/JDK and dependency repositories/offline caches.".into()];
            caution.push("Global Gradle caches are not equivalent to project caches.".into());
        }
        "target" => {
            let rust = lookup(&["Cargo.toml"], false);
            let lock = lookup(&["Cargo.lock"], false);
            let maven = lookup(&["pom.xml"], false);
            let marker = lookup(&[".rustc_info.json", "CACHEDIR.TAG"], true);
            if rust {
                kind = "Rust build output".into();
                evidence = if lock { "MANIFEST + LOCK" } else { "MANIFEST" };
                prereq=vec!["Cargo, matching Rust toolchain, sources, dependency crates and native libraries.".into()]
            } else if maven {
                kind = "Maven build output".into();
                evidence = "MANIFEST";
                prereq = vec!["Maven/JDK, pom.xml, sources and dependencies.".into()]
            } else if marker {
                kind = "Likely compiler cache".into();
                evidence = "MANIFEST";
                prereq = vec!["Identify the manifest and exact toolchain.".into()]
            } else {
                return None;
            }
        }
        "bin" | "obj" => {
            let mut projects = vec![];
            for parent in &ancestors {
                if fileguard::ordinary_tree(parent).is_err() {
                    continue;
                }
                if let Ok(entries) = fs::read_dir(parent) {
                    for entry in entries.take(512).flatten() {
                        let p = entry.path();
                        if p.extension().and_then(|e| e.to_str()).is_some_and(|x| {
                            matches!(fold(x).as_str(), "csproj" | "fsproj" | "vbproj")
                        }) && regular(&p)
                        {
                            projects.push(rel(root, &p))
                        }
                    }
                }
            }
            if projects.is_empty() {
                return None;
            }
            let lock = lookup(&["packages.lock.json"], false);
            lookup(&["global.json"], false);
            manifests.extend(projects);
            kind = ".NET output".into();
            evidence = if lock { "MANIFEST + LOCK" } else { "MANIFEST" };
            prereq = vec!["Matching .NET SDK, project sources and restored dependencies.".into()];
        }
        "build" | "dist" | "cmake-build-debug" | "cmake-build-release" => {
            let cmake = lookup(&["CMakeLists.txt"], false) && lookup(&["CMakeCache.txt"], true);
            let gradle = lookup(
                &[
                    "build.gradle",
                    "build.gradle.kts",
                    "settings.gradle",
                    "settings.gradle.kts",
                ],
                false,
            );
            let js = lookup(&["package.json"], false);
            let maven = lookup(&["pom.xml"], false);
            let python = lookup(&["pyproject.toml", "setup.py"], false);
            if cmake {
                kind = "CMake build output".into();
                evidence = "MANIFEST";
                prereq = vec![
                    "CMake, matching compiler/generator, source and configuration flags.".into(),
                ]
            } else if gradle {
                kind = "Gradle build output".into();
                evidence = "MANIFEST";
                prereq = vec!["Gradle, matching JDK, project sources and dependencies.".into()]
            } else if js || maven || python {
                kind = "Possible project build/distribution output".into();
                evidence = "MANIFEST";
                prereq = vec!["Confirm build command and retain release-only artifacts.".into()];
                caution.push(
                    "Distribution folders may contain irreplaceable manually prepared releases."
                        .into(),
                );
            } else {
                return None;
            }
        }
        ".dart_tool" => {
            kind = "Dart/Flutter generated state".into();
            let project = lookup(&["pubspec.yaml"], false);
            let lock = lookup(&["pubspec.lock"], false);
            evidence = if project && lock {
                "MANIFEST + LOCK"
            } else if project {
                "MANIFEST"
            } else {
                "NAME ONLY"
            };
            prereq = vec![
                "Matching Dart/Flutter SDK, pubspec, source files and package dependencies.".into(),
            ];
        }
        _ => {
            kind = "Framework build cache".into();
            let project = lookup(&["package.json"], false);
            let lock = lookup(
                &[
                    "package-lock.json",
                    "pnpm-lock.yaml",
                    "yarn.lock",
                    "bun.lock",
                ],
                false,
            );
            evidence = if project && lock {
                "MANIFEST + LOCK"
            } else if project {
                "MANIFEST"
            } else {
                "NAME ONLY"
            };
            prereq = vec![
                "Matching framework, package manager, source/configuration and dependencies."
                    .into(),
            ];
        }
    }
    Some(Candidate {
        path: rel(root, path),
        kind,
        evidence: evidence.into(),
        manifest_paths: manifests.into_iter().collect(),
        prerequisites: prereq,
        regeneration: "UNKNOWN — not attempted".into(),
        downloadable: "UNKNOWN — no network verification".into(),
        size_bytes: 0,
        file_count: 0,
        skipped: 0,
        hardlink_count: 0,
        complete: true,
        warnings: caution,
    })
}
fn advance(r: &mut Inventory, max: usize, c: &AtomicBool, progress: &mut dyn FnMut(usize)) -> bool {
    if c.load(Ordering::Relaxed) {
        r.cancelled = true;
        return false;
    }
    if r.visited >= max {
        r.truncated = true;
        return false;
    }
    r.visited += 1;
    if r.visited % 100 == 0 {
        progress(r.visited)
    }
    true
}
fn directory_ok(p: &Path, root_meta: &fs::Metadata) -> bool {
    fs::symlink_metadata(p).is_ok_and(|m| {
        m.is_dir()
            && !fileguard::linked(&m)
            && !local::offline(&m)
            && local::same_volume(&m, root_meta)
    })
}
fn measure(
    path: &Path,
    root_meta: &fs::Metadata,
    candidate: &mut Candidate,
    r: &mut Inventory,
    max: usize,
    c: &AtomicBool,
    progress: &mut dyn FnMut(usize),
) {
    let mut stack = vec![(path.to_owned(), 0usize)];
    let mut bytes_only = true;
    while let Some((dir, depth)) = stack.pop() {
        if r.cancelled || r.truncated {
            break;
        }
        if depth > 64 || !directory_ok(&dir, root_meta) {
            candidate.skipped += 1;
            candidate.complete = false;
            bytes_only = false;
            continue;
        }
        let list = match fs::read_dir(&dir) {
            Ok(x) => x,
            Err(_) => {
                candidate.skipped += 1;
                candidate.complete = false;
                continue;
            }
        };
        for e in list {
            if !advance(r, max, c, progress) {
                candidate.complete = false;
                break;
            }
            let e = match e {
                Ok(x) => x,
                Err(_) => {
                    candidate.skipped += 1;
                    candidate.complete = false;
                    continue;
                }
            };
            let n = match e.file_name().into_string() {
                Ok(x) => x,
                Err(_) => {
                    candidate.skipped += 1;
                    candidate.complete = false;
                    bytes_only = false;
                    continue;
                }
            };
            if skip_name(&n) {
                candidate.skipped += 1;
                candidate.complete = false;
                bytes_only = false;
                continue;
            }
            let m = match fs::symlink_metadata(e.path()) {
                Ok(m) => m,
                Err(_) => {
                    candidate.skipped += 1;
                    candidate.complete = false;
                    continue;
                }
            };
            if fileguard::linked(&m) || local::offline(&m) || !local::same_volume(&m, root_meta) {
                candidate.skipped += 1;
                candidate.complete = false;
                bytes_only = false;
                continue;
            }
            if m.is_dir() {
                stack.push((e.path(), depth + 1));
                bytes_only = false
            } else if m.is_file() {
                candidate.file_count += 1;
                candidate.size_bytes += m.len() as u128;
                #[cfg(unix)]
                {
                    use std::os::unix::fs::MetadataExt;
                    if m.nlink() > 1 {
                        candidate.hardlink_count += 1
                    }
                }
                if !matches!(
                    n.to_lowercase().rsplit_once('.').map(|x| x.1),
                    Some("pyc" | "pyo")
                ) {
                    bytes_only = false
                }
            } else {
                candidate.skipped += 1;
                candidate.complete = false;
                bytes_only = false
            }
        }
    }
    if r.cancelled || r.truncated {
        candidate.complete = false
    }
    if candidate.kind == "Python bytecode cache" && !bytes_only {
        candidate.evidence = "NAME ONLY".into();
        candidate
            .warnings
            .push("Unexpected non-bytecode entries found inside __pycache__.".into())
    }
    if candidate.hardlink_count > 0 {
        candidate
            .warnings
            .push("Hard links detected: logical size may not equal recovered disk space.".into())
    }
    #[cfg(windows)]
    candidate
        .warnings
        .push("Hardlink count unknown on Windows in metadata-only mode.".into());
    if !candidate.complete {
        candidate
            .warnings
            .push("Size is partial because entries were skipped or scan stopped.".into())
    }
}
pub fn inventory(
    root: &Path,
    max: usize,
    c: &AtomicBool,
    mut progress: impl FnMut(usize),
) -> Result<Inventory, String> {
    if !(1..=2_000_000).contains(&max) {
        return Err("max_entries must be 1–2,000,000".into());
    }
    fileguard::ordinary_tree(root)?;
    let root = std::path::absolute(root).map_err(|_| "Invalid folder")?;
    if root.parent().is_none() {
        return Err("Select project/workspace, not entire filesystem".into());
    }
    if root.ancestors().any(|p| {
        p.file_name()
            .and_then(|x| x.to_str())
            .is_some_and(restricted_root)
    }) {
        return Err("Credential or repository metadata outside scope".into());
    }
    let meta = fs::symlink_metadata(&root).map_err(|_| "Folder unavailable")?;
    if local::offline(&meta) {
        return Err("Offline/cloud folder outside scope".into());
    }
    let mut r = Inventory {
        root: ".".into(),
        candidates: vec![],
        visited: 0,
        skipped: 0,
        truncated: false,
        cancelled: false,
    };
    let mut stack = vec![(root.clone(), 0usize)];
    while let Some((dir, depth)) = stack.pop() {
        if !advance(&mut r, max, c, &mut progress) {
            break;
        }
        if depth > 64 || !directory_ok(&dir, &meta) {
            r.skipped += 1;
            continue;
        }
        if let Some(mut item) = classify(&dir, &root) {
            measure(&dir, &meta, &mut item, &mut r, max, c, &mut progress);
            r.candidates.push(item);
            if r.cancelled || r.truncated {
                break;
            }
            continue;
        }
        let list = match fs::read_dir(&dir) {
            Ok(x) => x,
            Err(_) => {
                r.skipped += 1;
                continue;
            }
        };
        for e in list {
            if !advance(&mut r, max, c, &mut progress) {
                break;
            }
            let e = match e {
                Ok(x) => x,
                Err(_) => {
                    r.skipped += 1;
                    continue;
                }
            };
            let n = match e.file_name().into_string() {
                Ok(x) => x,
                Err(_) => {
                    r.skipped += 1;
                    continue;
                }
            };
            if skip_name(&n) {
                r.skipped += 1;
                continue;
            }
            let m = match fs::symlink_metadata(e.path()) {
                Ok(m) => m,
                Err(_) => {
                    r.skipped += 1;
                    continue;
                }
            };
            if fileguard::linked(&m) || local::offline(&m) || !local::same_volume(&m, &meta) {
                r.skipped += 1
            } else if m.is_dir() {
                stack.push((e.path(), depth + 1))
            }
        }
        if r.cancelled || r.truncated {
            break;
        }
    }
    r.candidates.sort_by(|a, b| {
        b.size_bytes
            .cmp(&a.size_bytes)
            .then(a.path.to_lowercase().cmp(&b.path.to_lowercase()))
    });
    Ok(r)
}
pub fn save(path: &Path, r: &Inventory) -> Result<(), String> {
    local::save(r, path, 64 * 1024 * 1024)
}
pub fn human_size(bytes: u128) -> String {
    if bytes < 1024 {
        return format!("{bytes} B");
    }
    let mut n = bytes as f64 / 1024.;
    let mut unit = "KiB";
    for next in ["MiB", "GiB", "TiB", "PiB", "EiB"] {
        if n < 1024. {
            break;
        }
        n /= 1024.;
        unit = next
    }
    format!("{n:.1} {unit}")
}

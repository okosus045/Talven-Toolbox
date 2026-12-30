from __future__ import annotations

import os
import stat
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable
from itertools import islice

CANDIDATES = {
    "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", ".nox", ".gradle", "target", "build", "dist", "bin", "obj", ".dart_tool",
    ".next", ".nuxt", ".svelte-kit", ".turbo", ".parcel-cache", "cmake-build-debug", "cmake-build-release",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".ssh", ".gnupg", ".aws", ".azure", ".kube",
    ".config", "AppData", "Windows", "System Volume Information", "$Recycle.Bin",
}
SKIP_DIRS = {name.casefold() for name in SKIP_DIRS}


@dataclass
class Candidate:
    path: str
    kind: str
    evidence: str
    manifest_paths: list[str] = field(default_factory=list)
    prerequisites: list[str] = field(default_factory=list)
    regeneration: str = "UNKNOWN — not attempted"
    downloadable: str = "UNKNOWN — no network verification"
    size_bytes: int = 0
    file_count: int = 0
    skipped: int = 0
    hardlink_count: int = 0
    complete: bool = True
    warnings: list[str] = field(default_factory=list)


@dataclass
class Inventory:
    root: str
    candidates: list[Candidate] = field(default_factory=list)
    visited: int = 0
    skipped: int = 0
    truncated: bool = False
    cancelled: bool = False

    def as_dict(self):
        return asdict(self)


def plain_stat(path: Path):
    try:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            return None
        return info
    except OSError:
        return None


def regular_file(path: Path) -> bool:
    info = plain_stat(path)
    return bool(info and stat.S_ISREG(info.st_mode))


def within(child: Path, parent: Path) -> bool:
    try:
        return os.path.commonpath((os.path.normcase(os.path.abspath(child)),
                                   os.path.normcase(os.path.abspath(parent)))) == os.path.normcase(os.path.abspath(parent))
    except ValueError:
        return False


def classify(path: Path, root: Path) -> Candidate | None:
    name = path.name.casefold()
    if name not in CANDIDATES:
        return None
    manifests: list[str] = []
    ancestors = []
    current = path.parent
    # Manifest checks are metadata only and never go beyond the selected root.
    if path != root:
        while within(current, root) and len(ancestors) < 4:
            ancestors.append(current)
            if current == root:
                break
            current = current.parent

    def lookup(names, include_candidate=False):
        roots = ([path] if include_candidate else []) + ancestors
        found = []
        for parent in roots:
            for filename in names:
                item = parent / filename
                if regular_file(item):
                    value = str(item)
                    if value not in manifests:
                        manifests.append(value)
                    found.append(value)
        return bool(found)

    def ancestor_has(names):
        return lookup(names)

    kind = name
    evidence = "NAME ONLY"
    prereq: list[str] = []
    caution = ["Directory name and manifest presence do not prove that every contained file is regenerable."]
    if name == "node_modules":
        kind = "JavaScript dependencies"
        package = ancestor_has(["package.json"])
        lock = ancestor_has(["package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb"])
        if package and lock:
            evidence = "MANIFEST + LOCK"
            prereq = ["Matching package manager and toolchain; intact project sources and lockfile.",
                      "Access to package registry/private dependencies or a complete trusted offline cache.",
                      "Use the project's documented locked installation procedure."]
        elif package:
            evidence = "MANIFEST"
            prereq = ["Project package.json and package manager; dependencies may resolve to different versions."]
        else:
            prereq = ["Locate the project's package manifest and lockfile before considering removal."]
        caution.append("Locally modified packages, linked dependencies and install-script outputs may not be recoverable.")
    elif name in {".venv", "venv", ".tox", ".nox"}:
        kind = "Python environment"
        config = lookup(["pyvenv.cfg"], include_candidate=True)
        project = ancestor_has(["pyproject.toml", "requirements.txt", "setup.py", "tox.ini", "noxfile.py", "Pipfile"])
        lock = ancestor_has(["uv.lock", "poetry.lock", "Pipfile.lock", "pdm.lock"])
        if (config or name in {".tox", ".nox"}) and project and lock:
            evidence = "MANIFEST + LOCK"
        elif config or project:
            evidence = "MANIFEST"
        prereq = ["Exact Python version and dependencies; platform-compatible wheels or required compiler.",
                  "Project's declared environment recipe and package index/offline artifacts."]
        caution.append("A virtual environment may include manually installed or locally built packages absent from lockfiles.")
    elif name == "__pycache__":
        kind = "Python bytecode cache"
        evidence = "KNOWN CACHE"
        prereq = ["Matching Python source modules and compatible interpreter. Python normally regenerates bytecode on import."]
        caution.append("Sourceless distributions may intentionally contain bytecode only.")
    elif name in {".pytest_cache", ".mypy_cache", ".ruff_cache"}:
        kind = "Python tool cache"
        evidence = "KNOWN CACHE"
        ancestor_has(["pyproject.toml", "pytest.ini", "mypy.ini", "ruff.toml", ".ruff.toml"])
        prereq = ["Original project sources and matching pytest/mypy/Ruff version and configuration."]
    elif name == ".gradle":
        kind = "Gradle project cache"
        if ancestor_has(["build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"]):
            evidence = "MANIFEST"
        prereq = ["Project sources/build scripts and matching Gradle/JDK.",
                  "Required plugins/dependency repositories or offline caches."]
        caution.append("Global Gradle caches are not equivalent to project caches; inspect before removal.")
    elif name == "target":
        rust = ancestor_has(["Cargo.toml"])
        cargo_lock = ancestor_has(["Cargo.lock"])
        maven = ancestor_has(["pom.xml"])
        marker = lookup([".rustc_info.json", "CACHEDIR.TAG"], include_candidate=True)
        if rust:
            kind = "Rust build output"
            evidence = "MANIFEST + LOCK" if cargo_lock else "MANIFEST"
            prereq = ["Cargo, matching Rust toolchain, project sources, dependency crates, optional native libraries."]
        elif maven:
            kind = "Maven build output"
            evidence = "MANIFEST"
            prereq = ["Maven, matching JDK, pom.xml, project sources and Maven dependencies."]
        elif marker:
            evidence = "MANIFEST"
            kind = "Likely compiler cache"
            prereq = ["Identify the project manifest and exact toolchain."]
        else:
            return None  # generic name without project evidence
    elif name in {"bin", "obj"}:
        # Project filenames are read as directory metadata only; do not inspect their contents.
        projects = []
        for parent in ancestors:
            try:
                with os.scandir(parent) as entries:
                    for entry in islice(entries, 512):
                        item = Path(entry.path)
                        if item.suffix.lower() in {".csproj", ".fsproj", ".vbproj"} and regular_file(item):
                            projects.append(str(item))
            except OSError:
                continue
        if not projects:
            return None
        manifests.extend(projects)
        ancestor_has(["global.json", "packages.lock.json"])
        kind = ".NET output"
        evidence = "MANIFEST + LOCK" if any(p.endswith("packages.lock.json") for p in manifests) else "MANIFEST"
        prereq = [".NET SDK matching project requirements, project sources and restored dependencies."]
    elif name in {"build", "dist", "cmake-build-debug", "cmake-build-release"}:
        cmake = ancestor_has(["CMakeLists.txt"]) and lookup(["CMakeCache.txt"], include_candidate=True)
        gradle = ancestor_has(["build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"])
        js = ancestor_has(["package.json"])
        maven = ancestor_has(["pom.xml"])
        python = ancestor_has(["pyproject.toml", "setup.py"])
        if cmake:
            kind = "CMake build output"
            evidence = "MANIFEST"
            prereq = ["CMake, matching compiler/generator, source and configuration flags."]
        elif gradle:
            kind = "Gradle build output"
            evidence = "MANIFEST"
            prereq = ["Gradle, matching JDK, project sources and dependencies."]
        elif js or python or maven:
            kind = "Possible project build/distribution output"
            evidence = "MANIFEST"
            prereq = ["Confirm which build command creates this folder and retain release-only artifacts."]
            caution.append("A distribution folder may contain irreplaceable manually prepared releases.")
        else:
            return None
    elif name == ".dart_tool":
        kind = "Dart/Flutter generated state"
        project = ancestor_has(["pubspec.yaml"])
        lock = ancestor_has(["pubspec.lock"])
        evidence = "MANIFEST + LOCK" if project and lock else "MANIFEST" if project else "NAME ONLY"
        prereq = ["Matching Dart/Flutter SDK; pubspec, source files and package dependencies."]
    else:
        kind = "Framework build cache"
        project = ancestor_has(["package.json"])
        lock = ancestor_has(["package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock"])
        evidence = "MANIFEST + LOCK" if project and lock else "MANIFEST" if project else "NAME ONLY"
        prereq = ["Matching framework, package manager, source/configuration and project dependencies."]

    return Candidate(str(path), kind, evidence, sorted(set(manifests)), prereq, warnings=caution)


def inventory(root: Path, *, max_entries: int = 200_000,
              cancelled: Callable[[], bool] | None = None,
              progress: Callable[[int], None] | None = None) -> Inventory:
    if max_entries < 1 or max_entries > 2_000_000:
        raise ValueError("max_entries must be from 1 to 2,000,000")
    root = root.absolute()
    info = plain_stat(root)
    if not info or not stat.S_ISDIR(info.st_mode):
        raise ValueError("Choose an existing real directory, not a symlink or reparse point.")
    if root.parent == root:
        raise ValueError("Select a project or workspace rather than an entire filesystem.")
    if any(part.casefold() in {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".git", ".hg", ".svn"} for part in root.parts):
        raise ValueError("Credential and repository-metadata directories are outside this inventory's scope.")
    report = Inventory(str(root))

    def advance() -> bool:
        if cancelled is not None and cancelled():
            report.cancelled = True
            return False
        if report.visited >= max_entries:
            report.truncated = True
            return False
        report.visited += 1
        if progress and report.visited % 100 == 0:
            progress(report.visited)
        return True

    def measure(path: Path, candidate: Candidate):
        stack = [path]
        pycache_only = True
        while stack and not report.truncated and not report.cancelled:
            current = stack.pop()
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        if not advance():
                            candidate.complete = False
                            break
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                                candidate.skipped += 1
                                candidate.complete = False
                                pycache_only = False
                            elif stat.S_ISDIR(info.st_mode):
                                if entry.name.casefold() in SKIP_DIRS:
                                    candidate.skipped += 1
                                    candidate.complete = False
                                    pycache_only = False
                                else:
                                    stack.append(Path(entry.path))
                            elif stat.S_ISREG(info.st_mode):
                                candidate.file_count += 1
                                candidate.size_bytes += info.st_size
                                if info.st_nlink > 1:
                                    candidate.hardlink_count += 1
                                if not entry.name.lower().endswith((".pyc", ".pyo")):
                                    pycache_only = False
                            else:
                                candidate.skipped += 1
                                candidate.complete = False
                                pycache_only = False
                        except OSError:
                            candidate.skipped += 1
                            candidate.complete = False
            except OSError:
                candidate.skipped += 1
                candidate.complete = False
        if report.cancelled or report.truncated:
            candidate.complete = False
        if candidate.kind == "Python bytecode cache" and not pycache_only:
            candidate.evidence = "NAME ONLY"
            candidate.warnings.append("Unexpected non-bytecode entries found inside __pycache__.")
        if candidate.hardlink_count:
            candidate.warnings.append("Hard links detected: logical size may not equal additional disk space recovered.")
        if not candidate.complete:
            candidate.warnings.append("Size is partial because entries were skipped or the scan stopped.")

    stack = [root]
    while stack and not report.cancelled and not report.truncated:
        current = stack.pop()
        if not advance():
            break
        candidate = classify(current, root)
        if candidate:
            measure(current, candidate)
            report.candidates.append(candidate)
            continue  # no overlapping candidates within measured cache folders
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if not advance():
                        break
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                            report.skipped += 1
                        elif stat.S_ISDIR(info.st_mode):
                            if entry.name.casefold() in SKIP_DIRS:
                                report.skipped += 1
                            else:
                                stack.append(Path(entry.path))
                    except OSError:
                        report.skipped += 1
        except OSError:
            report.skipped += 1
    report.candidates.sort(key=lambda c: (-c.size_bytes, c.path.casefold()))
    return report


def human_size(value: int) -> str:
    number = float(value)
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    for unit in units:
        if number < 1024 or unit == units[-1]:
            return f"{number:.1f} {unit}" if unit != "B" else f"{int(number)} B"
        number /= 1024
    return str(value)


def format_report(report: Inventory) -> str:
    total = sum(c.size_bytes for c in report.candidates)
    lines = [f"Root: {report.root}", f"Candidates: {len(report.candidates)} · Logical bytes: {human_size(total)}"]
    for candidate in report.candidates:
        lines += [f"\n[{candidate.evidence}] {candidate.path}", f"  {candidate.kind}: {human_size(candidate.size_bytes)} ({candidate.file_count} files)",
                  "  Regeneration: " + candidate.regeneration, "  Downloadability: " + candidate.downloadable]
        lines.extend("  Manifest: " + p for p in candidate.manifest_paths)
        lines.extend("  Prerequisite: " + value for value in candidate.prerequisites)
        lines.extend("  Warning: " + warning for warning in candidate.warnings)
    lines.append(f"\nVisited {report.visited:,}; skipped {report.skipped:,}.")
    if report.cancelled or report.truncated:
        lines.append("WARNING: inventory stopped early; totals and evidence are incomplete.")
    lines.append("Read-only evidence. No automatic deletion or regeneration; logical size is not guaranteed free space.")
    return "\n".join(lines)

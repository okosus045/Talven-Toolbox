# CacheProof 0.2.0
Native Rust metadata-only inventory of recognizable cache/build folders. No Python runtime, file content reads, deletion, package installation, build, download, registry lookup or telemetry.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- --gui
    cargo run -- ./Projects --json
    cargo run -- ./Projects --max-entries 100000 --output report.json
    cargo test --all-features --locked

Run cacheproof.exe --gui after Windows release build. Native egui accepts explicit project/workspace path, visit limit, background scan/cancel, evidence filtering, candidate selection, logical-size display, prerequisites, warnings and explicit new-only JSON report. Root absolute path omitted (shown "."), relative evidence paths may contain personal information; recognized sensitive components masked. Report exact logical sizes and human-readable display.

Evidence tiers:
- MANIFEST + LOCK: nearby recognized local manifest/configuration and lockfile names.
- MANIFEST: recognized manifest/configuration or cache marker.
- KNOWN CACHE: recognized conventional cache type.
- NAME ONLY: cache-like name without stronger evidence, or unexpected bytecode folder contents.

None is a safety rating. Regeneration remains UNKNOWN — not attempted; downloadability UNKNOWN — no network verification. Metadata filename presence only, not validation of contents, lockfile consistency, dependency availability, local modifications, build recipes or reproducibility. Generic bin/obj/target/build/dist without relevant evidence excluded. Recognizes JavaScript/Python/Gradle/Maven/Rust/.NET/CMake/Dart/Flutter/framework caches. At most four nearby ancestors within root; .NET project-name lookup bounded to 512 entries per nearby directory.

Only metadata, no file opens for candidate content. Link/reparse, detected offline placeholders, separate Unix mounted filesystems, common credential/repository metadata trees and recognized sensitive filenames skipped. Candidates measured once, nested candidates not double-listed. Logical size is not allocated or reclaimable bytes; Unix hardlinks noted, Windows hardlink count unknown in metadata-only mode. Sparse/compressed/shared data may differ. Partial sizes flagged, default 200,000 traversal visits (directories may count twice), max 2,000,000 and depth cap 64. Use stable trusted workspace; not hardened concurrent filesystem sandbox. No automatic cleanup or safety guarantee. New-only streamed reports up to 64 MiB; failed export may leave new partial file, never delete unknown paths. CLI 0 successful inventory (check truncation/partial flags), 2 invalid input/error. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](CacheProof-0.2.0-native-source.zip)

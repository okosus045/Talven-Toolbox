# PathCheck 0.2.0
Native Rust metadata-only delivery folder portability audit. No Python, content reads, rename, copy, move, delete or network.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- --gui
    cargo run -- ./delivery --prefix-length 30 --json
    cargo run -- ./delivery --max-entries 50000 --max-depth 64 --output report.json
    cargo test --all-features --locked

Run pathcheck.exe --gui after Windows release build. Native egui accepts an explicit local folder path, destination prefix UTF-16 length, entry/depth limits, background audit/cancellation, filterable findings and new-only JSON export. The prefix includes destination separators, default 12.

Checks Windows reserved/control characters, device names, trailing dot/space, invisible format/bidi characters, common 255-unit/byte component limits and estimated legacy 259-visible UTF-16 Windows / 4095-visible-byte POSIX paths. Sibling collisions under case-insensitive, NFC and trailing-dot/space normalized comparison; non-NFC names, links/reparse points, special/unavailable entries and non-Unicode names. Non-Unicode entries are marked and excluded rather than traversed. Link targets not read. No full filesystem root scan. Windows UNC refused.

Suggestions sanitize/normalize/bound text and preserve short extensions when possible, avoid all original sibling keys and previous proposals. One already portable collision spelling may remain. Very long parent paths can have no basename-only solution. Suggestions are never executed, no reference rewrite or reservation. Actual target collation and long-path support depend on OS/filesystem/application.

Default 100,000 entries/depth 64; maximum CLI 1,000,000 entries/depth 256. Conflict previews limited to 16. Incomplete results flagged. Metadata report omits absolute root (shown as "."), retains relative path evidence/suggested names; review before sharing. New reports never overwrite; failed export may leave new partial output. Use a stable trusted directory; not an adversarial concurrent filesystem sandbox.

Documentation: [Windows naming](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file), [maximum path length](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation).

CLI success 0 even with findings, 2 input/error. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PathCheck-0.2.0-native-source.zip)

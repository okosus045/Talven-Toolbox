# RenamePlan 0.2.0
Native Rust migration of the metadata-only batch rename preview. Never renames, moves, copies, deletes or reads file contents. No Apply / Undo executor, no Python runtime.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- --gui
    cargo run -- --folder ./Photos --mode slug --match '*.jpg'
    cargo run -- --folder ./Photos --mode date-number --start 1 --date 2026-01-01 --report photo-plan.json
    cargo run -- --folder ./Documents --recursive --mode pattern --pattern '{stem}-{n:03d}{ext}'
    cargo test --all-features --locked

Run renameplan.exe --gui after Windows release build. Native egui window accepts explicit folder, rule, selection glob, sequence/date/limits, recursive/hidden options; background preview/cancel, status filter and explicit new report outside the inspected folder.

Modes normalize (NFC + stem cleanup), lowercase, slug, spaces, date-number and pattern. Final extension unchanged in non-template modes. Templates accept only {name}, {stem}, {ext}, {date}, {n} and number width up to 32; no expressions, attribute access or conversions. Date is UTC modification date or explicit YYYY-MM-DD. Sequence deterministic by normalized relative path. Basename glob case-sensitive. All existing siblings (including unselected entries, directories and links) count for occupied-destination conflicts. Proposed collisions, Windows-invalid/reserved/long components, parent path collisions, NFC/case spelling-only warning and invisible formatting checked. Occupied destinations stay blocked even if another proposal would eventually leave. No staging execution order.

Default 200,000 entries, maximum 1,000,000; recursive depth cap 64. Links/reparse points, separate Unix filesystems, unreadable/non-Unicode entries not traversed; unavailable or capped scans fail closed. Windows UNC refused. Reports omit absolute source root and file contents; relative names and explicit template/glob strings can be sensitive. Control/invisible characters are escaped for readable display. Inverse mapping exists only for nonempty collision-free preview with no global errors; explanatory, not an undo command. Reports new-only outside scanned folder, max 128 MiB streamed JSON; failed output may leave a new partial file, never removed automatically. Use stable local folders; not an adversarial filesystem sandbox or future reservation.

CLI status: 0 nonempty collision-free preview, 1 blocked/incomplete/empty, 2 invalid input/export failure. CLI console capped at first 1000 rows; full report available via explicit export. GUI cancellation supported. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](RenamePlan-0.2.0-native-source.zip)

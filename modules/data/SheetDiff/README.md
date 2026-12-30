# SheetDiff 0.2.0 — Rust native port
[Русский](README.ru.md)

Compare local CSV/TSV tables by unique row keys instead of row order, including composite keys. Native egui window and CLI, no Python runtime, uploads, network, or original file modifications.
Rust stable/Cargo. First build fetches dependencies; runtime offline.
```sh
cargo run
cargo run --no-default-features -- old.csv new.csv --key id
cargo run --no-default-features -- old.csv new.tsv --key id --key region --left-separator comma --right-separator tab --report comparison.json
cargo test --no-default-features --locked
```
GUI: select files, formats, load headers, select common keys, compare. Counts-only JSON report is new-only, no keys/values/header names/paths. Reveal affected keys locally only by explicit option (`--preview` or checkbox), max 100. Exact, case-sensitive composite keys; each component nonblank, duplicates rejected both sides. Match shared columns by name; schema-only changes counted separately. Unchanged row means matching values in shared non-key columns, not identical whole schema. Strict quoted multiline parser, malformed/ragged rows and blank/duplicate headers rejected. Ambiguous structurally valid separator interpretations require explicit selection even if one has invalid headers. Single-column files require explicit separator. UTF BOM/UTF-8 auto, legacy CP1251/CP1252 explicit. Each source: 16 MiB, 100k rows, 256 columns, 1M cells, 131072-character field limit. Source metadata rechecked; concurrent changes may escape detection. Report exclusive creation, no overwrite, partial output possible on write failure. CLI 0 successful comparison, 2 error.

Linux synthetic integration checks: 18/18 pass, actual CLI exercised, default native GUI feature passed `cargo check`. Real desktop interaction and Windows/macOS not verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](SheetDiff-0.2.0-native-source.zip)

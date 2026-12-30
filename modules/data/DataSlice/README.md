# DataSlice 0.2.0 — Rust native port
[Русский](README.ru.md)
Split selected local CSV/TSV by logical rows or exact encoded bytes, preserving quoted multiline records, header repetition, and optional formula escaping. Native egui desktop + CLI; no Python runtime, uploads, execution, or original modifications. Rust stable/Cargo; build-time dependencies, offline runtime.
```sh
cargo run
cargo run --no-default-features -- preview --file large.csv --rows 1000
cargo run --no-default-features -- preview --file large.tsv --target-kib 500 --delimiter tab
cargo run --no-default-features -- split --file large.csv --target-bytes 500000 --output-dir sliced-parts --delimiter comma
cargo test --no-default-features --locked
```
Choose exactly one criterion: --rows, --target-bytes, --target-kib (1 KiB=1024 bytes). Row budget includes BOM, repeated header, quoting, delimiters, CRLF for each data part; not completion marker. A record is never split; if too large, no output published. GUI: choose source, formats, mode, amount, options and preview, choose existing parent/new directory name, export. Background work can be cancelled; CLI Ctrl-C requests cancellation (130). No raw row values or source path/hashes in aggregate reports.

Input encoding auto BOM/UTF-8; explicit UTF-8(-sig), UTF-16(-le/-be), UTF-32, CP1251, CP1252, Latin-1. --delimiter auto|comma|tab|semicolon|pipe; sample shape heuristics reject competing plausible separators, single-column uses extension convention. --out-delimiter same|comma|tab|semicolon|pipe; --no-header, --no-bom, --escape-formulas, --max-rows, --max-parts. Quote-all UTF-8 output with CRLF, BOM default. Ragged rows preserved and counted; header-only produces one part; empty/malformed input rejected. Formula-like cells (including full-width prefixes and leading control/format/space) flagged; preserve default, optional apostrophe prefix. Review spreadsheet data; not universal sanitizer.

Bounds 128 MiB source, 512 MiB total serialized output, 16 MiB encoded record, 1 MiB parsed field, 1024 columns, 200k logical records and 4096 parts by default, configurable up to 1M/10k. Input decoding uses bounded memory (may retain decoded text in memory), rows/parts processed incrementally; OS handle limits may reduce practical maximum part count because owned files are pinned for cleanup.

Preview exact bytes/digests, no output. Export stages in exclusively created temp directory, reruns source and compares metadata, reports, digests with preview. Then creates new destination exclusively, copies and verifies each part and checks again immediately before writing verified COMPLETE.json last. No overwrite; not atomic directory transaction. Retained handles prove output identity before best-effort cleanup; uncertain paths/foreign entries are never intentionally removed. Cancellation/error or OS restrictions may leave incomplete folder/staging. Use trusted stable destinations; not hardened against malicious concurrent filesystem edits. Never treat a folder without valid COMPLETE.json as complete, and reverify important output. CLI 0 success, 2 error, 130 cancellation.

Linux: 25 synthetic core/integration tests pass including exact budget, stale digest, foreign replacement cleanup, CLI preview+split, default GUI cargo check. Live GUI/Windows/macOS unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](DataSlice-0.2.0-native-source.zip)

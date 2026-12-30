# SheetPivot 0.2.0 — Rust native port
[Русский](README.ru.md)

Local CSV/TSV categorical aggregation, native egui GUI and CLI. Count rows; optional numeric column, exact decimal sum/min/max and exact mean rational using integer-backed decimal arithmetic. No Python runtime, network, upload, input changes or financial advice. Rust stable/Cargo; dependencies built once, runtime offline.
```sh
cargo run
cargo run --no-default-features -- data.csv --group category --group region
cargo run --no-default-features -- data.csv --group category --numeric amount --separator comma --export summary.csv --report counts.json
cargo test --no-default-features --locked
```
Select table, format, group columns and optional numeric column. Default counts-only report omits labels, headers, aggregate values and paths. `--preview` or GUI checkbox reveals up to 100 groups locally; explicit export includes all aggregate labels and values. Formula-like labels get apostrophe prefix: review before opening in a spreadsheet or sharing; not universal sanitizer. New-only outputs, no overwrite, partial output possible on failed write.

Strict comma/tab/semicolon/pipe delimiter inference based on structural validity; ambiguous or single-column files require explicit selection, even if an alternative has invalid headers. Quoted multiline records; reject malformed/ragged rows, blank/duplicate headers. UTF BOM/UTF-8 auto, CP1251/CP1252 explicit. Exact category labels/case, blank categories retained and counted. Numeric literal decimal/exponent, no locale coercion, infinity/NaN or formulas; missing/invalid numeric rows counted but excluded. Bounds: input 16 MiB, 100k rows, 256 columns, 1M cells, 131072 chars/field, 10k groups; 100-char numeric literal, exponent and adjusted magnitude ±100. Uses arbitrary-precision integer coefficient at fixed 10^-100 scale so sums/min/max exact and no binary floating point. Mean is exact numerator/denominator plus decimal round-to-nearest ties-even at 28 significant digits. Numeric signed zero is canonicalized; no valid values gives blank metrics. Output CSV preflight 64 MiB limit. Metadata rechecked, not atomic source snapshot.

Linux synthetic tests: 18/18 pass including real CLI and exact decimal edge cases. Default GUI feature passed `cargo check`; actual desktop interaction and Windows/macOS not verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](SheetPivot-0.2.0-native-source.zip)

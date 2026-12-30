# TableJoin 0.2.0 — Rust native port
[Русский](README.ru.md)
Local CSV/TSV inner/left joins of two local tables by unique nonblank keys. Native egui window and CLI; no Python runtime, uploads, edits, or execution. Rust stable/Cargo; dependencies at build time, offline runtime.
```sh
cargo run
cargo run --no-default-features -- left.csv right.csv --key id
cargo run --no-default-features -- left.csv right.tsv --key id --right-key user_id --join left --left-separator comma --right-separator tab --export joined.csv
cargo test --no-default-features --locked
```
GUI: select tables/format, load headers, select paired key columns (pairing in displayed header order), mode, preview; export only with explicit disclosure checkbox. CLI repeated keys in pairing order; absent right-key uses same names. Exact case-sensitive keys, duplicates/blank components rejected both sides. Strict multiline parser, malformed/ragged rows and blank/duplicate headers rejected. Ambiguous structurally valid separator interpretations require explicit selection even if one has invalid headers; single-column tables require explicit separator. UTF BOM/UTF-8 auto, CP1251/CP1252 explicit.
Left columns retained, right key columns omitted, non-key right columns appended. Header collisions get distinct left./right. prefixes and suffixes including collisions after formula escaping. Inner preserves matching left rows, left preserves all left with blank right fields when unmatched. Counts-only preview/report includes matched/unmatched/output rows and columns/collision counts, no names/values/paths. Explicit UTF-8 BOM CSV export includes joined values; formula-like text prefixed with apostrophe (including negative-looking text). Review before spreadsheet opening/sharing; not universal sanitizer. New-only, no overwrite, partial output possible on failed write. Each source: 16 MiB, 100k rows, 256 columns, 1M cells, 131072 chars/field; output up to 2M cells / 64 MiB with size preflight. In-memory source metadata recheck, not atomic snapshot.

Linux: 15/15 synthetic integration and real CLI tests passed; native GUI feature passed cargo check. Live GUI interaction/Windows/macOS unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](TableJoin-0.2.0-native-source.zip)

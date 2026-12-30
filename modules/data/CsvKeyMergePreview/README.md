# CsvKeyMergePreview
[Русский](README.ru.md)
Native Rust/egui cardinality validation before joining two explicitly selected comma CSV files. Header required, one-based key columns, optional trim/lowercase. Counts blank keys, duplicate groups, common/unmatched distinct keys and hypothetical Cartesian pair count, without exposing raw keys. Only duplicate-free/nonblank one-to-one inner join exported; unmatched rows omitted, both headers prefixed with source/index. Explicit new-only copy, formula-like values retained: import as text. Each 8 MiB UTF-8/25k rows/128 cols/500k cells, key4096 bytes/cell128 KiB.

    cargo run --locked -- left.csv right.csv --left-key 1 --right-key 2
    cargo run --locked -- left.csv right.csv --output joined.csv --confirm-merge
    cargo run --locked --features gui -- --gui

Exit 0 complete unique match, 1 unresolved/unmatched, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

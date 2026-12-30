# CsvMissingValueMap
[Русский](README.ru.md)
Native Rust/egui CSV completeness map for explicit selected columns and missing markers. Default empty string, repeated --marker replaces default (use --marker "" to include empty); exact, optional trim/lowercase. GUI heatmap first 100 records and column totals. Detail record numbers and missing column indices, no raw cells/header names/markers. 8 MiB UTF-8/50k rows/256 cols/64 selected/1M cells/128 KiB per cell, 32 markers, 20k detail rows. New-only report, no edits.

    cargo run --locked -- records.csv --columns 1,3 --marker "" --marker NA --trim
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

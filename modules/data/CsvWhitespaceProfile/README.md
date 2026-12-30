# CsvWhitespaceProfile
[Русский](README.ru.md)
Native Rust/egui selected CSV column whitespace metadata. Empty/whitespace-only distinct, leading/trailing Unicode whitespace, tabs, quoted newline and trim-change counts (overlap possible). No trimming, no raw data/header names, no source changes. 8 MiB UTF-8/50k rows/256 cols/128 selected/1M cells/128 KiB per selected cell, header required. New-only report.

    cargo run --locked -- records.csv --columns 1,3
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

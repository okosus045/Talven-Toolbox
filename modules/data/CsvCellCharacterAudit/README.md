# CsvCellCharacterAudit
[Русский](README.ru.md)
Native Rust/egui selected CSV column audit for control/format/bidi/non-ASCII space codepoints. Metadata only: record, column, scalar index, category, U+ codepoint; no raw cells/header names. Many characters legitimate (tab/quoted newline), not exhaustive security scan. 8 MiB UTF-8/50k rows/256 cols/128 selected/1M cells/128 KiB per cell/20k details. New report only.

    cargo run --locked -- records.csv --columns 1,3
    cargo run --locked --features gui -- --gui

Exit 0 no indicators, 1 flagged, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

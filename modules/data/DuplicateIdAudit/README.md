# DuplicateIdAudit
[Русский](README.ru.md)
Native Rust/egui local CSV duplicate key audit. Select one or multiple 1-based column indices (header required); optional trim and Unicode lowercase. Shows groups by data-record numbers, not IDs/header names; missing/empty composite keys separate. Quoted commas/newlines handled by CSV parser. No changes. 8 MiB UTF-8/50k rows/256 columns, 8 key columns/4096 bytes per selected key, fixed record width. New-only report.

    cargo run --locked -- records.csv --columns 1,3 --trim --ignore-case
    cargo run --locked --features gui -- --gui

Exit 0 unique/nonempty keys, 1 needs review, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

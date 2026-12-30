# CsvRowFilter
[Русский](README.ru.md)
Native Rust/egui manual comma CSV row filtering. Header required, one-based column, eq/ne/contains/empty/nonempty, optional trim/lowercase. Preview counts only, explicitly confirmed new copy; original unchanged. Selected cells including formula-like strings preserved, not sanitized; import as text. Use GUI or --value-file for private predicate values (shell history otherwise). 8 MiB UTF-8/50k rows/256 cols/1M cells and 128 KiB/cell.

    cargo run --locked -- records.csv --column 2 --op eq --value active
    cargo run --locked -- records.csv --column 2 --op nonempty --output subset.csv --confirm-filter
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

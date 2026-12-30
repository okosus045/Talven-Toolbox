# ColumnWidthProfiler
[Русский](README.ru.md)
Native Rust/egui selected CSV column width profile. Header required, one-based indices; per-column min/max/total Unicode scalar counts, histogram 0 / 1–8 / 9–32 / 33–128 / 129–512 / 513+. Not grapheme clusters, terminal or rendered width. Quoted newlines counted in parsed cell length. No raw values/header names. 8 MiB UTF-8/50k rows/256 cols/128 selected/1M cells/128 KiB per selected cell. New-only report.

    cargo run --locked -- records.csv --columns 1,3
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

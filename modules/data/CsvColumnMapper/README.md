# CsvColumnMapper
[Русский](README.ru.md)
Native Rust/egui manual comma CSV column rename/reorder/drop, explicit selected file with header, one-based indices. Preview summary, counts formula-like fields without outputting values; explicit confirmation to write new file only. Preserves parsed values in selected columns, including potentially dangerous formula strings; no evaluation or sanitization. Import as text and review. All fields quoted, formatting may change. 8 MiB UTF-8/50k rows/256 cols/1M selected cells, 128 KiB per selected cell, unique indices/new headers.

    cargo run --locked -- records.csv --column 3:Name --column 1:Id
    cargo run --locked -- records.csv --column 2:Label --output copy.csv --confirm-mapping
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

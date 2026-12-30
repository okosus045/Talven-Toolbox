# CsvRowNumberer
[Русский](README.ru.md)
Native Rust/egui add explicit index column to local comma CSV with header. Start/positive step, front/back; one number per parsed data record, quoted multiline handled. Reject duplicate header/overflow; parsed values retained including formula-like strings (not evaluated or sanitized), import as text. New output only after confirmation, summary no raw cells. 8 MiB UTF-8/50k rows/255 source columns/1M output cells/128 KiB per cell.

    cargo run --locked -- records.csv --start 10 --step 5 --front
    cargo run --locked -- records.csv --output numbered.csv --confirm-numbering
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

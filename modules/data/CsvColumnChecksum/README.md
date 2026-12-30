# CsvColumnChecksum
[Русский](README.ru.md)
Native Rust/egui stable SHA-256 fingerprint of ordered selected parsed CSV columns. Scheme v1: marker, BE u64 column count and indices, header flag, optional header cells; each cell encoded BE u64 UTF-8 byte length then bytes; row marker 0x52 and cells; end marker 0x45 and BE u64 row count. No raw values in report, fingerprint can still identify data. CSV quoting/line ending outside fields ignored, row order matters. 8 MiB UTF-8/50k rows/256 cols/128 selected/1M cells/128 KiB cell. New-only report, no edits.

    cargo run --locked -- records.csv --columns 1,3 --include-header
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

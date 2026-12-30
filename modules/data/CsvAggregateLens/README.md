# CsvAggregateLens
[Русский](README.ru.md)
Native Rust/egui manual local CSV group/count, optional fixed-point decimal sum (0–6 decimal places, no rounding, exponent or locale syntax; bounded i128 arithmetic). Blank/invalid excluded and counted, sums may be partial. Group exact strings; labels and sums opt-in, no raw cells/header names. 8 MiB UTF-8/50k rows/256 cols/1M cells/10k groups/key4096 bytes. No edits, report new-only.

    cargo run --locked -- records.csv --group 1 --sum 2 --scale 2 --include-sums
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

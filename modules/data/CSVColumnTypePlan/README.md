# CSVColumnTypePlan
[Русский](README.ru.md)
Native Rust/egui local CSV parseability profile for selected one-based columns (header required). Mutually exclusive empty/boolean/i64/finite numeric candidate/ISO date/RFC3339 timestamp/text buckets, conservative schema suggestion and empty flag. Leading zeros kept text; integer-looking IDs may still be IDs, dates/numbers may have semantics; not schema inference guarantee, precision review required. No values/header names/output conversion. 8 MiB UTF-8/50k rows/256 cols/64 selected/1M selected cells/128 KiB per cell. New-only report.

    cargo run --locked -- records.csv --columns 1,3 --trim
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

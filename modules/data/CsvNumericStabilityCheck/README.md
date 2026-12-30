# CsvNumericStabilityCheck
[Русский](README.ru.md)
Native Rust/egui selected CSV numeric stability evidence. Decimal/scientific grammar, finite f64, overflow, nonzero underflow to zero, mixed notation, >15 lexical significant digits and integer outside ±(2^53−1). Approximate finite min/max opt-in. Indicators not proof of rounding loss, not exact decimal arithmetic; sensitive values/header names omitted. 8 MiB UTF-8/50k rows/256 cols/128 selected/1M cells/128 KiB per cell. New-only report.

    cargo run --locked -- records.csv --columns 1,3 --include-range
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

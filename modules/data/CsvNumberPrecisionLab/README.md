# CsvNumberPrecisionLab

Manual decimal cells (one per line), optional +/- and dot, up to 38 digits. Counts scale and mathematically exact IEEE 754 binary64 representation via factors of five and significant bits. Not full CSV, no exponent notation/trust claims; no raw numeric values.

## Run

Rust stable, native eframe desktop (no browser), local file input or pasted text.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features



Bounded UTF-8 input; no network, writes only explicit new report; existing files refused. Errors exit nonzero. GUI compilation tested on Linux; live interaction/Windows/macOS not verified. MIT. [Русский](README.ru.md)

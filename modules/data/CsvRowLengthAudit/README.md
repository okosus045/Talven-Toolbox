# CsvRowLengthAudit
[Русский](README.ru.md)
Native Rust/egui strict comma CSV row width audit. Header first; expected data width from header or explicit override. Short/long rows with logical record and physical line span, quoted multiline supported. Invalid quote syntax stops at first fault with physical line and zero-based byte offset; remaining unknown. Blank record counts one empty field. No raw values. 4 MiB UTF-8/100k records/1024 fields/20k width details. New report only.

    cargo run --locked -- records.csv --expected 3
    cargo run --locked --features gui -- --gui

Exit 0 rows match, 1 width mismatch, 2 malformed/error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

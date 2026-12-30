# CsvQuoteRoundTrip
[Русский README](README.ru.md)
Parse selected local CSV/TSV, serialize using explicit output delimiter/quote-all/LF or CRLF, reparse and verify exact decoded cells and logical record shapes before optional new table output. Native GUI and CLI, JSON report counts only, value preview explicit. Source unchanged.
```sh
cargo run --release -- --gui
cargo run --release -- input.csv --source comma --dest tab --quote-all --output new.tsv
cargo test --no-default-features --locked
```
Strict UTF-8/BOM, explicit comma/tab/semicolon/pipe, double-quoted multiline and escaped quotes; ragged records preserved, blank record one empty field. Input ≤8MiB, output ≤24MiB, 100k rows/1024 columns/1M cells. Equality under own parser not byte identity. Formula-like cells warned but preserved intentionally; not safe spreadsheet sanitization. New output may expose raw values. MIT.

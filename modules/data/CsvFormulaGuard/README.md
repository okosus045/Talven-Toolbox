# CsvFormulaGuard
[Русский](README.ru.md)
Native Rust/egui local formula-prefix review for CSV (comma/semicolon/tab). Flags leading =,+,-,@ or fullwidth equivalents after leading whitespace/control, and leading tab/newline. False positives (e.g. negative numbers) intentional; no spreadsheet engine, no execution. Reports record/column/category only, header counted as record. Optional explicit new CSV copy quotes all fields and prefixes flagged parsed cells with apostrophe; changes cell content and formatting. Spreadsheets/import settings differ; not guaranteed safe, use text import and review. 8 MiB UTF-8/50k records/256 columns/1M cells, 128 KiB/cell; no original changes.

    cargo run --locked -- records.csv
    cargo run --locked -- records.csv --output review.csv --confirm-export
    cargo run --locked --features gui -- --gui

Exit 0 no indicators, 1 flagged (even if copy exported), 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

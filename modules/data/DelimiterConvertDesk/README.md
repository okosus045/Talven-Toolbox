# DelimiterConvertDesk
[Русский](README.ru.md)
Native Rust/egui strict local delimited-text conversion (comma/semicolon/tab/pipe). Quote at field start, doubled quotes, LF/CRLF/CR records, quoted embedded newlines preserved; blank record one empty field. Ragged widths retained. All output fields quoted, record separators LF, final separator added. Parsed field values preserved including formula-like strings: import as text; no evaluation or sanitization. Summary only, explicit new output. 8 MiB UTF-8/50k records/1024 fields/1M cells/128 KiB per cell/24 MiB output.

    cargo run --locked -- records.csv --from comma --to tab
    cargo run --locked -- records.csv --from comma --to tab --output copy.tsv --confirm-conversion
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

# DelimitedFieldCounter
[Русский](README.ru.md)
Native Rust/egui strict delimited field counter for explicit pasted or selected UTF-8 text. Comma/semicolon/tab/pipe, quote only at field start, doubled quotes, multiline quoted fields, LF/CRLF/CR records. Blank record = one empty field; no extra record after trailing newline. Histogram fields/record, optional expected width and mismatch record indices. No raw values. 2 MiB/100k records/1024 fields/20k mismatch details. New report only.

    cargo run --locked -- records.txt --delimiter pipe --expected 3
    cargo run --locked --features gui -- --gui

Exit 0 all conform/no expected width, 1 mismatch, 2 malformed/error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

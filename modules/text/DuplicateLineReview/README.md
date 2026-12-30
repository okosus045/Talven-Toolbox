# DuplicateLineReview
[Русский](README.ru.md)
Native Rust/egui local duplicate-line review. Exact UTF-8 line text excluding CRLF/LF/CR, optional trim/Unicode lowercase. Groups by 1-based positions, no raw text in summary. Explicit new-only unique copy keeps first original line bytes and ending; may change meaning/final newline, review. 4 MiB/100k lines/128 KiB per line, no original changes.

    cargo run --locked -- file.txt --trim
    cargo run --locked -- file.txt --output unique.txt --confirm-unique
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

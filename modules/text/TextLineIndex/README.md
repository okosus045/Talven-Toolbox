# TextLineIndex
[Русский](README.ru.md)
Native Rust/egui selected local UTF-8 line index: zero-based byte offsets, byte/Unicode scalar lengths, CRLF/LF/CR/no-ending, 1-based line numbers. No extra empty row after final newline. Raw line retrieved only by explicit line selection; default index/report no text/path. 8 MiB/100k lines, 256 KiB selected-line cap. New-only index report, no original changes.

    cargo run --locked -- file.txt
    cargo run --locked -- file.txt --line 3
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

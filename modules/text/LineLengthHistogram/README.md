# LineLengthHistogram
[Русский](README.ru.md)
Native Rust/egui local pasted or selected UTF-8 line length distribution: bytes or Unicode scalars, fixed buckets, min/max, nearest-rank P50/P90/P95/P99, 20 longest line positions. CRLF/LF/CR excluded, no extra line after final newline. Not grapheme/display width. No raw text/path in report. 4 MiB/100k lines, new-only report.

    cargo run --locked -- file.txt --bytes
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

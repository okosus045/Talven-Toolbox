# DocumentWordFrequency
[Русский](README.ru.md)
Native Rust/egui local selected UTF-8 text token frequency, Unicode alphanumeric groups plus combining marks, NFC, full casefold default or case-sensitive. Simple tokenization not linguistic segmentation/stemming. Top ranks/counts default; reveal normalized tokens explicitly (source words may be private). No external fetch or upload. 4 MiB/200k tokens/100k distinct/token1024 bytes/top1000. New-only report.

    cargo run --locked -- document.txt --top 50
    cargo run --locked -- document.txt --reveal-tokens
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

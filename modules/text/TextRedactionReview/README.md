# TextRedactionReview
[Русский](README.ru.md)
Native Rust/egui local heuristic redaction review. Explicit paste or selected UTF-8 text file. Email-like, IPv4-like, password/secret/token assignment line patterns and optional exact literals; overlapping spans are merged. Default CLI output counts only; preview explicit and new-only export requires review confirmation. Unmatched private content may remain, no anonymization guarantee. Text limit 2 MiB, 32 literals/512 bytes, 100k matches. No network, clipboard monitoring or original changes.

    cargo run --locked -- file.txt
    cargo run --locked -- file.txt --show-preview
    cargo run --locked -- file.txt --output clean.txt --confirm-review
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI compiled; visual and Windows runtime unverified.

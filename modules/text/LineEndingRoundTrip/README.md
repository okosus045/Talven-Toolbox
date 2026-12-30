# LineEndingRoundTrip
[Русский](README.ru.md)
Native Rust/egui strict local UTF-8 (no NUL) newline normalization with explicit verification: split original bytes into payload+ending, reconstruct exact original bytes, serialize selected LF/CRLF only, resplit and verify identical each payload and newline presence plus target endings. Preserves non-newline bytes, BOM, final newline presence. Normalized copy alone cannot recover mixed original endings; not an archival reversible codec. 8 MiB/200k lines; explicit new copy/report, no raw bytes in report.

    cargo run --locked -- file.txt --to crlf
    cargo run --locked -- file.txt --to lf --output normalized.txt --confirm-normalize
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

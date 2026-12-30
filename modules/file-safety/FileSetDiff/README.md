# FileSetDiff
[Русский](README.ru.md)
Native Rust/egui manual filename list comparison (one name per UTF-8 line). Exact or full Unicode casefold, counts added/removed/unchanged/spelling variants, duplicate/equivalent rows ambiguous. Names hidden by default, line indices always shown. Pure string comparison, no filesystem discovery, no delete/move. 2 MiB/list/20k rows/1024 bytes each. New-only report.

    cargo run --locked -- old.txt new.txt --ignore-case
    cargo run --locked --features gui -- --gui

Exit 0 no differences, 1 changes/ambiguous, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

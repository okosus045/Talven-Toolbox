# JsonLinesDesk
[Русский](README.ru.md)
Native Rust/egui local JSONL validation: one JSON value per UTF-8 line, type counts, line/column fault summary, optional reject blanks/require objects. Report omits raw JSON values, keys, parser error texts and path. Syntax only, duplicate keys not detected, no schema or correctness guarantee. 8 MiB, 100k lines, 256 KiB/line, 10k fault details and parser recursion limit. No file changes; new-only report.

    cargo run --locked -- records.jsonl --object-only --strict-blank
    cargo run --locked --features gui -- --gui

Exit 0 no errors, 1 invalid lines, 2 setup/read error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

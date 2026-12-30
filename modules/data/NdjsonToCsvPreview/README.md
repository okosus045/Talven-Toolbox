# NdjsonToCsvPreview
[Русский](README.ru.md)
Native Rust/egui local NDJSON to CSV preview and explicit new-only export. Nonblank lines must be objects, duplicate top-level keys rejected; selected exact keys only, no recursive flattening. String/boolean/number/null accepted; null → empty, missing only by option, arrays/objects rejected for selected keys. Number representation preserved by arbitrary-precision JSON parser. Values including formula-like strings remain; import as text. 8 MiB UTF-8/50k lines/256 KiB line/128 fields/1M cells/128 KiB cell. Summary omits values/field names.

    cargo run --locked -- records.jsonl --field id --field label
    cargo run --locked -- records.jsonl --field id --output copy.csv --confirm-conversion
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

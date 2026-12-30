# MarkdownReferenceLint
[Русский README](README.ru.md)
Local explicit reference-style Markdown lint: [text][id], [id][] uses versus one-line [id]: destination definitions, missing, duplicate and not-explicitly-used definitions. Native GUI filter/CLI, new JSON only. No destination URLs copied/fetched.
```sh
cargo run --release -- --gui
cargo run --release -- document.md --json
cargo test --no-default-features --locked
```
Simple subset, case-folded/space-normalized IDs, common fences/inline code and escaped references skipped. Shortcut [id] not analyzed, so unused means no explicit use, not definitive dead definition. No nested/multiline/container/HTML parsing. 4MiB/100k lines/50k occurrences, max 256-char labels. IDs may be sensitive; report only when intended. MIT.

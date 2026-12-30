# MarkdownTableColumnCheck
[Русский README](README.ru.md)
Local Markdown pipe-table width audit: header/separator column count, per-row mismatches and line positions. Native GUI issue filter/CLI, exclusive new JSON. No cell text exported or source edits.
```sh
cargo run --release -- --gui
cargo run --release -- document.md --json
cargo test --no-default-features --locked
```
Simple header + dash separator (≥3 dashes/cell), contiguous pipe rows, optional edge pipes; treats escaped and balanced inline-code pipes as literal. Common code fences skipped. Not full GFM/container parsing; tables must be separated by non-pipe lines. 4MiB/100k lines/1024 columns, 10k tables/50k findings. MIT.

# MarkdownFrontMatterLint
[Русский README](README.ru.md)
Local Markdown front matter linter, native GUI and CLI. Checks initial --- block, duplicate keys, required keys, common title/date/draft/tags fields. Strict flat YAML-like subset: plain/quoted scalar, JSON-style scalar array; no parsing/evaluation of tags, aliases, anchors, nested/block values, inline comments or arbitrary code. Reports only names, line numbers and codes, no values/body.

```sh
cargo run --release -- --gui
cargo run --release -- post.md --require title --require date --json
cargo test --no-default-features --locked
```
Date YYYY-MM-DD Gregorian calendar; tags JSON-style list of strings. Not full YAML or static-site-generator schema. 4MiB file, 128KiB/2000 lines front matter, 100 required names. New-only JSON, no original modification/network. MIT.

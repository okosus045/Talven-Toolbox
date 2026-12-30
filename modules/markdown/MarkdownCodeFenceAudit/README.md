# MarkdownCodeFenceAudit
[Русский README](README.ru.md)
Local Markdown fence audit: backtick/tilde marker, opening/closing lines, code line counts, unclosed fences, language counts and unlabeled blocks. Native GUI filter/CLI, new JSON only. Code text never exported or executed.

```sh
cargo run --release -- --gui
cargo run --release -- document.md --json
cargo test --no-default-features --locked
```
Top-level CommonMark-style subset: up to 3 leading spaces, ≥3 equal markers, closing same marker ≥ opener, trailing whitespace only. No container/list/blockquote parsing. Language first info token only, sanitized other; not language validation. 4MiB/100k lines/10k fences. No network or original changes. MIT.

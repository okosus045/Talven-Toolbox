# MarkdownFootnoteCheck
[Русский README](README.ru.md)
Local bounded footnote audit for Markdown: [^label] references and [^label]: definitions, missing/unused/duplicate definitions with line numbers, native GUI filtering and new JSON. No body/definition text exported.

```sh
cargo run --release -- --gui
cargo run --release -- article.md --json
cargo test --no-default-features --locked
```
Simple inline reference and up-to-three-space definition syntax, Unicode case-folded/whitespace-normalized identifiers, common fences/inline code/escaped refs skipped. Not general CommonMark/GFM parser; nested/indented continuation text may be skipped. 4MiB/100k lines/50k occurrences, labels ≤256 chars. Names may be sensitive; report only when intended. No network or source changes. MIT.

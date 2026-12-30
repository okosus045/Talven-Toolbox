# MarkdownOutline 0.2 (Rust)
[Русский](README.ru.md)

Local Markdown structure viewer. Native egui desktop and CLI, up to 32 explicitly selected UTF-8 files. Worker/cancellation between lines/files. ATX H1–H6 and common single/multiline Setext headings, ignore fenced/indented code and HTML comments, unclosed markers, nearest lower-level parent hierarchy, gaps and unique approximate anchors, approximate word counts (heading/prose/introduction/direct/subtree). Select a heading to navigate the plain-text line preview; no HTML rendering or link opening.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- README.md
cargo run --no-default-features -- README.md GUIDE.md --json
cargo run --no-default-features -- README.md --include-headings --json
cargo run --no-default-features -- README.md --toc-output contents.md
cargo test --no-default-features
```

Default summary includes selected paths/counts/issue lines but not titles/anchor text. Explicit include-headings and TOC include content; review before sharing. TOC escaped labels and percent-encoded fragments, new-only file, not a document rewrite; refused for partial outlines. Anchor approximation NFC/lowercase with letters/numbers/marks, hyphen/underscore, whitespace → hyphens, unique suffixes. Common markup stripping and numeric/common named entities; complex inline syntax and uncommon named entity handling may differ from Python. Not full CommonMark AST; renderer-specific anchors, containers, frontmatter and HTML blocks can differ. No network, script execution or asset fetch.

Limits 2 MiB per file, 100000 lines, 10000 headings, 4096 characters per title. Direct links/reparse points/UNC paths rejected. CR/LF normalized in local preview only. Rust/egui source; no Windows binary or visual GUI test claimed. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](MarkdownOutline-0.2.0-native-source.zip)

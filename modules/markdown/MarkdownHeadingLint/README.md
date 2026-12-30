# MarkdownHeadingLint
[Русский](README.ru.md)
Native Rust/egui local Markdown heading lint. Top-level ATX, simple one-line Setext, ignore fenced/indented code; detects level jumps and repeated approximate anchor bases, not exact renderer-specific IDs. Complex nested blocks/inline markup not fully parsed. Reports line/level/flags; titles/anchor text opt-in. 2 MiB UTF-8/100k lines/10k headings. No rendering, links, source mutation; new-only report.

    cargo run --locked -- README.md --include-titles
    cargo run --locked --features gui -- --gui

Exit 0 no warnings, 1 flags, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

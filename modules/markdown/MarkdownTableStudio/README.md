# MarkdownTableStudio
Native Rust desktop and CLI to align a single Markdown pipe table. Preserves cell content, supports escaped pipes and matching inline backtick spans, alignment markers and Unicode display-width estimates. Preview/edit alignment before explicit new-file export.

    cargo run --release -- --gui
    cargo run --release -- table.md --output formatted.md
    cargo run --release -- --stdin --json
    cargo test --no-default-features

Single-table subset, not a CommonMark renderer: no HTML execution, arbitrary Markdown document parsing, multi-line cells or implicit column repair. Backtick spans containing pipes are accepted by this tool; some Markdown renderers may require escapes. UTF-8, max 512 KiB input/1 MiB output, 1000 rows and 40 columns; alignment based on Unicode width (actual editor glyph widths may differ). Export is new-only; no original changes or network. A failed write can leave partial new output. CLI JSON includes table cells: review before sharing. MIT. [Русский](README.ru.md)

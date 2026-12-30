# MarkdownLinkGraph
[Русский README](README.ru.md)

Offline documentation graph. Select a directory, optionally include subfolders, analyze Markdown links, browse document incoming/outgoing counts and edges (including missing/excluded local Markdown targets), filter, and export a new JSON report. External URL values are omitted and never fetched. No originals changed.

```sh
cargo run --release -- --gui
cargo run --release -- docs --recursive --json
cargo test --no-default-features --locked
```

A deliberately limited inline Markdown link parser: simple links, optional angle destinations, no reference links, wiki links, HTML parsing, nested destinations or full CommonMark conformance. Skips common code fences/inline code and images; fragments and non-Markdown destinations not validated. Missing/excluded includes files outside selected scope or safety limits, not definitive dead links. Up to 1,000 files, 10,000 entries, depth 16, 1MiB/file and 20,000 edges. Skips linked paths; use stable trusted folder, not a race-proof sandbox. JSON can reveal filenames; inspect before sharing. MIT.

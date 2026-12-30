# LinkAudit 0.2 (Rust)
[Русский](README.ru.md)

Offline Markdown/HTML link and anchor audit for a trusted selected documentation folder. Native egui GUI chooses folder, optional site-root mode, worker/cancel, filter by status and relative paths, new-only JSON. Redact export paths enabled by default in GUI. CLI normal report retains relative paths/fragments; --redacted removes targets and substitutes document IDs.

```sh
cargo run --release -- gui
cargo run --no-default-features -- check ./docs
cargo run --no-default-features -- check ./docs --redacted --output audit.json
cargo run --no-default-features -- check ./docs --site-root-links
cargo test --no-default-features
```

Single-line Markdown links/images/balanced destination parentheses, definitions and missing explicit references, common angle autolinks, static HTML href/src/id/name and approximate heading slugs with duplicates. Fences and approximate inline code ignored, HTML script/style content not executed or inspected as generated links. Markdown unresolved anchors are advisory; HTML static missing anchors error. External schemes/protocol-relative URLs unchecked; no DNS/HTTP/browser activity. External URL values and query strings not exported. Leading slash unchecked by default; optional site-root maps it lexically inside selected root. Percent-decode paths/fragments, reject escaping paths, controls/backslashes and conservative Windows-unsafe components (trailing dot/space, colons, device names). Some legitimate Unix-only filenames are consequently skipped. File/directory existence and cached static anchors only.

Bounds: 50k entries, 5000 documents, 100k observations, 2 MiB per document, 64 MiB total selected file bytes, 16384 chars per Markdown line, traversal depth 256. Invalid UTF-8/oversized files skipped, limits and errors explicit. Linux/POSIX uses openat directory descriptors + no-follow and file identity checks. Windows checks direct/intermediate reparse and metadata, not resistant to hostile concurrent parent-directory swaps. Select stable trusted local tree (not mounted/mapped network locations). Links/reparse and common cache/dependency folders skipped. No mutation, execution, or repair. No full CommonMark/HTML renderer: approximate parsing, multiline links, dynamic anchors, shortcut refs, CSS, routing/index paths and base URL resolution unsupported. HTML base links unchecked.

Reports can still contain identifying relative filenames/fragments; review before sharing. New report only, partial new output may remain after write failure without deleting paths. CLI 0 no error-level results, 1 error-level links, 2 scan/export failure. Visual desktop and Windows path implementation unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](LinkAudit-0.2.0-native-source.zip)

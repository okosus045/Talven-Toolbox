# MarkdownListAudit
[Русский README](README.ru.md)
Local style diagnostics for simple Markdown list lines: indentation multiple/jumps/tabs, preferred bullet marker, mixed marker at same level, optional ordered increment check. Native GUI filter/CLI, new JSON only, body text omitted.
```sh
cargo run --release -- --gui
cargo run --release -- document.md --indent 2 --marker '-' --sequence --json
cargo test --no-default-features --locked
```
Style heuristic, not general Markdown parser. Blank lines preserve context, other non-list text resets, common fenced code skipped. Ordered repeated 1 valid Markdown; sequence opt-in. Tabs counted as selected step and flagged. 4MiB/100k lines/50k items, step 1–8. No network/original modification. MIT.

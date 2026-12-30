# ChangelogDiff
[Русский README](README.ru.md)
Local comparison of exact unique bullet entries between selected release sections in one Markdown changelog. Native GUI lists versions, chooses old/new and filters changes. CLI can list, compare, export new JSON. Counts only by default; opt into entry text.

```sh
cargo run --release -- --gui
cargo run --release -- CHANGELOG.md --old 1.0 --new 2.0 --include-entries --json
cargo test --no-default-features --locked
```
Recognizes simple `## [version]` or `## version`, `### category`, single-line hyphen/star/plus bullets; common code fences skipped. Not general Markdown, semantic change or version ordering analysis. Exact category+entry equality, duplicate bullets collapsed. UTF-8 file ≤4MiB/100k lines/50k entries. No network or original modifications; exclusive output. MIT.

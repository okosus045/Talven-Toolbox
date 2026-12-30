# CsvHeaderDiff
[Русский README](README.ru.md)
Compare two explicit first logical CSV/TSV header records. Separate delimiter choices, exact added/removed occurrence counts (duplicates preserved), duplicate positions, blank counts, common unique relative reorder and absolute shifts. Native GUI filter/CLI, exclusive new JSON. No data rows parsed or exported.

```sh
cargo run --release -- --gui
cargo run --release -- old.csv new.tsv --new-delimiter tab --json
cargo test --no-default-features --locked
```
UTF-8/BOM, explicit comma/tab/semicolon/pipe, strict double quotes, quoted multiline header, limit 1MiB/1024 columns. Exact case/space-sensitive identity. Relative reorder only common unique names, not ambiguous duplicates. Header names can be sensitive; report only when intended. No network or source changes. MIT.

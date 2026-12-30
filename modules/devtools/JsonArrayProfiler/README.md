# JsonArrayProfiler
[Русский README](README.ru.md)
Local bounded JSON array profiling: top-level type counts, object row count, distinct fields, mixed-type fields and missing-field counts. Optional exact field-name/type-count table. Native GUI, CLI and exclusive new JSON report. No raw element/field values exported.

```sh
cargo run --release -- --gui
cargo run --release -- records.json --include-fields --json
cargo test --no-default-features --locked
```
Shallow profile, nested values categorized only, missing relative to object rows, null present. Not full schema inference/validation. 8MiB UTF-8/100k rows/10k fields/1M field occurrences; duplicate JSON keys and reserved serde_json private number marker keys rejected, arbitrary-precision numbers accepted. Field names opt-in (may be sensitive). No network or original modifications. MIT.

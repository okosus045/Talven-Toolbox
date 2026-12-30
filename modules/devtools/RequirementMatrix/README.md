# RequirementMatrix
[Русский README](README.ru.md)
Local CSV/TSV traceability summary linking recorded requirements and tests. Select exact header names, inspect unmapped requirements, missing IDs, duplicate/conflicting mappings, unknown statuses and counts of all-recorded-tests-pass/incomplete. Optional requirement-detail list and filter. New-only JSON, no raw row values by default.

```sh
cargo run --release -- --gui
cargo run --release -- matrix.csv --delimiter comma --json
cargo test --no-default-features --locked
```
Default headers requirement,test,status; statuses pass/fail/pending/blocked case-insensitive, IDs trimmed case-sensitive. Duplicate identical status grouped; conflicting statuses never pass. Blank requirements ignored/counted. Evidence is not proof of actual coverage, correctness or safety. Strict table parser, bounded 16MiB/100k rows/256 cols/1M cells, explicit delimiter on ambiguity. No network or original modifications. MIT.

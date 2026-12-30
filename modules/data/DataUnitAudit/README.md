# DataUnitAudit
[Русский README](README.ru.md)
Local CSV/TSV numeric value and unit-label consistency check. Select value/unit headers and explicit expected unit, see finite numeric/missing/invalid counts, expected/missing/unexpected units, mixed label count, rows both numeric and expected. Optional unit-label profile; omitted by default. Native GUI, CLI and exclusive new JSON report.

```sh
cargo run --release -- --gui
cargo run --release -- measures.csv --expected-unit kg --delimiter comma --json
cargo test --no-default-features --locked
```
Exact trimmed case-sensitive labels (m != M), finite f64 syntax, no automatic conversions, dimensional inference, calibration or proof of measurement correctness. No raw numeric values; explicit label profile may reveal text cells. Strict bounded CSV 16MiB, 100k rows, 256 columns, 1M cells, explicit delimiter if ambiguous. No network or original modifications. MIT.

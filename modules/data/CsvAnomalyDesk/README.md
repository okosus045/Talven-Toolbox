# CsvAnomalyDesk
[Русский README](README.ru.md)
Native local CSV/TSV profiling: exact duplicate rows, missing/whitespace-only cells, distinct and repeated nonblank values, numeric/other counts and IQR outlier counts. GUI filtering and new JSON report; default no raw cells or numeric quartiles/min/max. Explicit opt-in numeric summary may reveal values. No upload or source modification.

```sh
cargo run --release -- --gui
cargo run --release -- data.csv --delimiter comma --json
cargo test --no-default-features --locked
```

IQR: linear-interpolated 25th/75th percentiles, strictly outside Q1−kIQR/Q3+kIQR. All nonblank values must be finite f64 and at least four numeric samples; otherwise N/A. No statistical certainty, fraud conclusion or financial advice. Exact textual equality for duplicates (case/space sensitive). Strict table parser rejects ambiguous delimiter unless selected, ragged and duplicate headers; multiline quoted records. Up to 16MiB, 100k rows, 256 columns, 1M cells. Reports include column names; inspect before sharing. MIT.

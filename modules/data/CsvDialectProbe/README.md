# CsvDialectProbe
[Русский README](README.ru.md)
Local CSV/TSV structure diagnostics for comma/tab/semicolon/pipe, double-quoted fields or explicit literal quote mode. Logical record count, modal/min/max width, inconsistent records, quote errors, quoted line breaks, LF/CRLF/CR record endings. Native table GUI/CLI and new JSON. No raw fields retained.

```sh
cargo run --release -- --gui
cargo run --release -- table.csv --json
cargo test --no-default-features --locked
```
UTF-8 BOM accepted, NUL rejected, 8MiB and 100k records/candidate. Counts treat blank records as one empty field; malformed quote state is diagnostic approximation. Unique consistent multicolumn candidate needs at least 2 records, no quote errors/ragged/truncation; not proof of intended dialect. No source modification or network. MIT.

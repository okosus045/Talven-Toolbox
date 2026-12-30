# CsvRecordDiff
[Русский README](README.ru.md)
Local CSV/TSV stable record-key comparison with per-field change profile: exact common-header changes, blank→value, value→blank, nonblank changes and whitespace-only representation shifts. Old/new-only records and added/removed columns separately. Native GUI, CLI, exclusive JSON. Default no key/raw values; explicit keys opt-in.
```sh
cargo run --release -- --gui
cargo run --release -- old.csv new.csv --old-key id --new-key id --delimiter comma --json
cargo test --no-default-features --locked
```
Unique nonblank exact keys required (duplicate/blank fail), headers matched by name, exact string compare; missing columns not silently equal to blanks. Unchanged common fields is not whole row identity. Strict bounded parser 16MiB per file/100k rows/256 cols/1M cells, explicit delimiter on ambiguity. No network or original modifications. MIT.

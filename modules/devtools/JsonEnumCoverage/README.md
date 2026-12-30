# JsonEnumCoverage
[Русский README](README.ru.md)
Local scalar enum usage counts: select explicit enum array or object containing only enum, and data JSON array; counts observed enum members, unused, matching/nonmatching scalar and nonscalar rows. Native GUI filter/CLI/new JSON. Default reports index/count only; explicit enum values opt-in.
```sh
cargo run --release -- --gui
cargo run --release -- data.json --schema enum.json --json
cargo test --no-default-features --locked
```
Scalar string/bool/null/number only, exact mathematical normalization of bounded numeric literals (1 = 1.0 = 1e0), equivalent enum duplicates rejected. Nonscalar data separate; no full schema/coverage guarantee. 8MiB/file, 10k enum/100k rows, 64KiB scalar string, 4096-byte numbers/exponent ±1M; strict duplicate object keys/reserved parser marker refused. No network or original modifications. MIT.

# SemverRangeLab
[Русский README](README.ru.md)
Test Rust semver requirements against explicitly supplied candidate versions or generated consecutive patch samples. Native GUI edits requirement/list, appends sample patch values, filters matches and exports new JSON. No registry, downloads, dependency solver or execution.

```sh
cargo run --release -- --gui
cargo run --release -- '^1.2' --candidate 1.8.0 --candidate 2.0.0 --json
cargo run --release -- '>=1.2, <2' --sample-from 1.2.0 --sample-count 10
cargo test --no-default-features --locked
```
Uses semver crate syntax (Cargo-style, not npm range syntax); prerelease behavior delegated to crate, sample patches stable only with no rollover. Up to 2000 supplied candidates (duplicates collapsed), 1000 generated, 4096-byte requirement. Sampling is not exhaustive and does not guarantee compatibility. MIT.

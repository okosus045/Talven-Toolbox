# TomlSectionDiff
[Русский README](README.ru.md)
Compare two local TOML documents: table/key-path presence, added/removed paths, type changes and parsed value changes. Native GUI filter, CLI, exclusive JSON. No actual values exported, paths opt-in.
```sh
cargo run --release -- --gui
cargo run --release -- old.toml new.toml --json
cargo test --no-default-features --locked
```
Strict TOML parser rejects duplicate definitions. Table nodes counted, children recursively compared as path segment arrays (quoted dotted key distinct), arrays atomic, float parsed f64 bit equality including signed zero/NaN. Formatting/comment changes ignored. 4MiB/file/depth64/100k nodes. No network/original edits. MIT.

Flattened path storage also limited to an estimated 16 MiB per document.

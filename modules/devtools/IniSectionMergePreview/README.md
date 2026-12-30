# IniSectionMergePreview
[Русский README](README.ru.md)
Preview merge conflicts between two selected local literal INI documents, names/counts only; choose explicit left/right policy or default refuse conflicts. Native GUI, CLI, exclusive new merged copy and optional JSON conflict report. Values shown only in requested merged preview/output.
```sh
cargo run --release -- --gui
cargo run --release -- left.ini right.ini --json
cargo run --release -- left.ini right.ini --conflict right --output merged.ini
cargo test --no-default-features --locked
```
Strict single-line key=value, [section], global keys, full-line ;/# comments. Duplicate sections/keys refused. Case-sensitive names, exact value text after =, no interpolation/includes/continuations. Merged sorted sections/keys, comments/formatting omitted, LF, left/right values may be secrets. 2MiB/50k lines each, 4MiB merged. No original edit/network. MIT.

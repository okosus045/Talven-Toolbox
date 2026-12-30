# IniSchemaCheck
[Русский README](README.ru.md)
Validate local INI files against explicit local JSON schema. Native GUI and CLI, strict section/key=value syntax, duplicate/missing/unknown keys and sections, types, numeric bounds and allowed values. Reports contain section/key names and codes, never configured values. No source modification, no includes/interpolation or network.

```json
{"sections":{"server":{"port":{"type":"integer","required":true,"min":1,"max":65535},"enabled":{"type":"boolean"}}},"allow_unknown":false}
```

```sh
cargo run --release -- --gui
cargo run --release -- config.ini --schema schema.json --json
cargo test --no-default-features --locked
```

Types string/integer(i64)/number(finite f64)/boolean(true,false). Numeric bounds use f64; for exact large integers prefer choices. Optional choices are literal strings. Case-sensitive names; global section named ""; only full-line ;/# comments, no continuation or inline stripping. UTF-8 4MiB/file and 100k lines. New-only report, exit 0 valid, 2 invalid, 1 operational error. Names themselves can be sensitive; inspect report before sharing. MIT.

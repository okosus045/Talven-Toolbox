# EnvVarTemplateCheck
[Русский README](README.ru.md)
Compare key names between explicit local .env template and actual .env. Native GUI shows missing/extra names, duplicate keys and malformed line numbers, filter and export new JSON. Values never printed/exported or validated; no environment access, scanning other files, shell, interpolation or uploads.

```sh
cargo run --release -- --gui
cargo run --release -- .env.example .env --json
cargo test --no-default-features --locked
```
Strict single-line KEY=value (optional export prefix, ASCII identifiers), comments/blank lines; quote/continuation multiline syntax rejected before reporting. Not full dotenv dialect or shell parser. Complete means template names found and no malformed/duplicate rows, extras allowed. 2MiB/file, 50k lines. Names themselves may be sensitive; report only when intended. No original modification/overwrite. MIT.

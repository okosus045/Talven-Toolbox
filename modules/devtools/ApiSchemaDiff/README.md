# ApiSchemaDiff
[Русский README](README.ru.md)
Local OpenAPI 3.0/3.1 JSON comparison: literal route/method additions/removals/changes, exact JSON subtree differences for parameters, requests, responses, security and other operation fields; components/global security flagged separately. Native GUI, CLI, exclusive new JSON. Counts only by default; route identifiers opt-in. No endpoint calls or remote references fetched.

```sh
cargo run --release -- --gui
cargo run --release -- old.json new.json --json
cargo test --no-default-features --locked
```
Not semantic compatibility or full OpenAPI schema validation. Description changes/array order count as differences, refs not resolved, callbacks/webhooks not expanded. Up to 8MiB/file, 5000 paths, 10000 methods; UTF-8/duplicate JSON keys rejected. No raw request values in report, route names may be sensitive. MIT.

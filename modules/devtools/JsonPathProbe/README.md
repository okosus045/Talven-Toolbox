# JsonPathProbe
[Русский README](README.ru.md)
Read-only local JSON Pointer selector: select document, enter exact RFC6901-style pointer, inspect found/type/length, optionally include selected value in local preview/new JSON report. Despite the name, no JSONPath wildcard/expression evaluation or remote links.

```sh
cargo run --release -- --gui
cargo run --release -- document.json --pointer '/items/0/name' --json
cargo test --no-default-features --locked
```
Empty pointer selects root; ~0 means tilde, ~1 slash; arrays decimal indices without leading zero. No fragment URI form. Duplicate JSON keys rejected, 8MiB UTF-8, 4096-byte/128-segment pointer. Default report no selected values or pointer text. Explicit value option may reveal private data; review before sharing. No upload or original modification, new-only outputs. MIT.

Arbitrary-precision numeric literals retained; reserved serde_json private number marker object keys are rejected to prevent parser ambiguity.

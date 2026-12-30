# HttpJsonShapeCheck
[Русский README](README.ru.md)
Offline check of pre-entered/captured JSON shape against explicit expected field types. Native editors or selected files, per-pointer matched/missing/mismatch, optional required=false, new JSON report. Despite name, never sends HTTP or inspects network, headers or status. No actual values in report.

Expected file example: `[{"pointer":"/items","type":"array"},{"pointer":"/meta/ok","type":"boolean","required":false}]`
```sh
cargo run --release -- --gui
cargo run --release -- body.json --expect fields.json --json
cargo test --no-default-features --locked
```
Exact RFC6901-style pointers, types object,array,string,number,boolean,null. Optional missing allowed, present wrong type fails. Invalid array index reported. Strict duplicate keys/reserved parser keys rejected. 8MiB JSON, expected file 1MiB/1000 checks. Not full schema validation or HTTP test. Names/pointers may reveal information; no network or modification. MIT.

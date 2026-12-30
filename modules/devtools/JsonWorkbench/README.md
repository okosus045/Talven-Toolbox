# JsonWorkbench 0.2 (Rust)
[Русский](README.ru.md)

Strict local JSON diagnostics, exact number formatting, native egui GUI. Select explicit file; expandable tree with 300-child page increments, hidden scalars until explicit reveal, diagnostics omit keys/values/paths. Explicitly reveal preview (100k characters), save new formatted file, save redacted diagnostics. Background parse, schema and formatting cancellation. GUI checks source size/mtime before formatting/export; these checks cannot prove a stable snapshot against concurrent same-size/same-mtime changes. Inputs never overwritten.

```sh
cargo run --release -- gui
cargo run --no-default-features -- check --file input.json --json
cargo run --no-default-features -- check --file input.json --schema schema.json --json
cargo run --no-default-features -- format --file input.json --style pretty --indent 2 --output formatted.json
cargo test --no-default-features
```

Strict grammar, decoded duplicate keys (including escaped surrogate pairs), character positions and first occurrence, duplicate tree members retained but block formatting. UTF-8/UTF-8 BOM/UTF-16/UTF-32 BOM. Escaped lone surrogate code units retained in output. JSON numeric tokens preserved exactly, order retained, non-ASCII escaped, whitespace representation changes. Limits 8 MiB inputs, 128 levels, 100000 nodes, 256-character numbers, 32 MiB output, 500 duplicate diagnostics. Input-limit conclusions indeterminate. CLI check redacted diagnostics (JSON with --json), format stdout explicitly contains source data and warns; never redirect over source.

## Schema: bounded built-in subset, not a full JSON Schema implementation
No external resource retrieval or network capability. Explicit selected local schema; unknown dialect and non-fragment references anywhere blocked. Supported subset: boolean schemas, type, enum/const, required/properties/additionalProperties, homogeneous items, 2020-12 prefixItems, uniqueItems, min/max items/properties/string length, numeric min/max/exclusive bounds/multipleOf, allOf/anyOf/oneOf/not/if/then/else, local JSON Pointer refs to definitions/$defs, common annotations. Exact bounded BigInt decimal arithmetic. Unknown keywords, unsupported reference types/dialects, unresolved references, overly expensive operations, depth/step/time limits or cancellation yield **no validity conclusion**. No schema remote lookup, custom format checking, regex patterns, dynamic references, anchors, tuple items in older drafts, resource IDs or full metaschema validation. This is intentionally narrower than Python's optional jsonschema engine. Up to 100 redacted violations with keyword and instance character location; no source key/path names or scalar values. 12-second cooperative validation deadline and 200k steps. Schema subset results are not a certification of full draft conformance.

Review exports containing content before sharing. New-only output; errors may leave incomplete newly created file, no deletion. Windows binary and visual GUI test not included. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](JsonWorkbench-0.2.0-native-source.zip)

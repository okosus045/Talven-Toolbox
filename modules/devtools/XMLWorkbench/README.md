# XMLWorkbench 0.2 (Rust)
[Русский](README.ru.md)

Local native egui XML navigator and structural preflight. Explicit file selection, background inspection, lazy expandable element hierarchy with names, source lines and attribute counts; attribute values/element text not displayed. Copy metadata explicitly, preserving counts and duplicate-ID lines but no names, ID values, paths or source contents.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- --file example.xml
cargo run --no-default-features -- --file example.xml --pretty-copy formatted.xml --accept-whitespace-changes
cargo test --no-default-features
```

Bounded UTF-8/BOM only, 1 MiB, depth 64, 10000 elements, 128 attributes per element (preflight includes namespace declarations), additional 200k token/100k tree-node bounds. Streaming quick-xml preflight rejects DOCTYPE (including empty), declared/external entities, processing instructions and unsupported encoding before strict roxmltree parse with DTD disabled. No external entity resolution, fetching, code execution or schema validation. Namespace-aware policy rejects XInclude, XML base, XSI schema locations; obvious href/src/schemaLocation/noNamespaceSchemaLocation/system/stylesheet attributes allow only empty values or same-document #fragments. Predefined/numeric entities remain allowed. Namespace URI identifiers and textual URL data are not fetched. Other XML vocabularies may encode references in other fields, but none are resolved. Fixed error text with line/column where available. Duplicate evidence for exact unqualified id/ID or xml:id only, not schema-derived IDs.

Pretty copy uses bounded quick-xml writer after mandatory preflight; preserves event content and prefixes but formatting may change significant whitespace, mixed content, CDATA serialization or signatures. Explicit GUI confirmation or CLI --accept-whitespace-changes is required, and output contains document data. New-only UTF-8 copy max 8 MiB; existing files refused, no deletion on failure. No input mutation, network, clipboard monitoring or history. Do not treat well-formed status as application compatibility. Review metadata before sharing; Windows and visual GUI verification separate. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](XMLWorkbench-0.2.0-native-source.zip)

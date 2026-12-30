# XmlNamespaceIndex
[Русский README](README.ru.md)
Offline XML namespace/name inventory: element/attribute counts, used and in-scope namespace URI counts, unnamespaced counts, distinct expanded names and depth. Native GUI/CLI, exclusive new JSON. Names and namespace URI values only explicitly included; never exports text/attribute values. DTD/external entity support disabled; no network.
```sh
cargo run --release -- --gui
cargo run --release -- document.xml --include-names --json
cargo test --no-default-features --locked
```
8MiB UTF-8/200k nodes/20k distinct names, depth 256, 2M namespace visits. In-scope URI union includes built-in XML namespace; URI strings are identifiers, never fetched. Not full schema/namespace validation, no XML execution. MIT.

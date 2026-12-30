# SPDXInventory
[Русский README](README.ru.md)
Local SPDX 2.2/2.3 JSON summary: packages, files, relationships, extracted-license and external-document counts, duplicate/invalid IDs, unresolved local relationship endpoints, declared/concluded license status. Optional explicit package listing. Native desktop and CLI; new-only JSON report. Default no names/versions/license expressions, creators, download URLs or file paths. No network.

```sh
cargo run --release -- --gui
cargo run --release -- manifest.spdx.json --json
cargo test --no-default-features --locked
```

This is inventory, not full SPDX schema validation, legal/license compliance or vulnerability advice. License expressions merely categorized as present/NONE/NOASSERTION/missing, not validated. External references counted, never followed. Local references are checked against document/packages/files only; other element kinds may appear unresolved. Max 16MiB UTF-8 JSON, 10k packages, 100k files and relationships. Duplicate JSON object keys rejected. Explicit package detail can expose private names; inspect before sharing. MIT.

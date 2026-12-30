# RustFeatureMatrix
[Русский README](README.ru.md)
Parse a selected local Cargo.toml or pasted TOML, inspect explicit and implicit optional dependency features, local edges, dependency feature syntax, unresolved bare references, DFS cycle examples and selected local transitive closure. Native GUI and CLI, new JSON report. No Cargo commands, build scripts or downloads.

```sh
cargo run --release -- --gui
cargo run --release -- Cargo.toml --feature default --json
cargo test --no-default-features --locked
```
Lexical approximation, not Cargo resolution; target conditions ignored, workspace/inherited deps not expanded, dep: suppression observed, dependency features not traversed. Cycle examples capped 100 (not exhaustive). UTF-8 2MiB, 1000 explicit features/10k edges; report may reveal names, no source changes. MIT.

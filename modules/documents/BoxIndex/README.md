# BoxIndex 0.2.0 — Rust native port
[Русский](README.ru.md)
Local household box/item inventory, no accounts, addresses, contacts, purchases, networking, upload, deletion or overwriting. Native egui window and CLI without Python. Rust stable/Cargo; dependencies at build time, offline runtime.
```sh
cargo run -- gui
cargo run --no-default-features -- new inventory.json
cargo run --no-default-features -- add-box inventory.json inventory-2.json B01
cargo run --no-default-features -- item inventory-2.json inventory-3.json I01 "Winter hat" 2 Clothing B01
cargo run --no-default-features -- item inventory-3.json inventory-4.json I01 "Winter hat" 3 Clothing B01
cargo run --no-default-features -- search inventory-4.json hat
cargo run --no-default-features -- labels inventory-4.json labels.svg
cargo test --no-default-features --locked
```
GUI: create/open inventory, add box IDs, search item text, select existing item to edit its exact ID, apply in memory, explicitly save new version. Unsaved changes prompt on new/open/close. No delete or rename function. Output SVG contains only box identifiers, fixed 100 × 36 mm cells in one column, no automatic printing. Print at actual size, arrange sheets in your viewer. JSON contains actual user-entered names/categories; protect like other household records.
Schema 1, exact fields, UTF-8 ≤4 MiB, rejects duplicate JSON keys, 1000 boxes and 10000 items, IDs 1–32 ASCII letters/digits/underscore/hyphen starting alphanumeric, case-insensitive uniqueness per type, exact matching box references, qty 1–1000000, name/category ≤120 printable chars, nonblank name. Unicode casefold search of ID/name/category/box. Source metadata checked during read. Writes exclusively create new files; partial new output may remain on failure; no cleanup deletion. Choose another filename to retry.
Linux: 21/21 synthetic tests including actual CLI, default native GUI feature passed cargo check. Live GUI/Windows/macOS unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](BoxIndex-0.2.0-native-source.zip)

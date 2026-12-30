# FileManifestCompare
[Русский](README.ru.md)
Native Rust/egui comparison of two explicitly selected SHA-256 inventories, not a file scanner. JSON object of relative names to 64-digit SHA256 or GNU SHA256SUMS text. Shows counts of additions/removals/changes/unchanged; details opt-in. No file data or hashes in report, no target path traversal, no overwrite. Strict UTF-8, max4 MiB, 25k rows, case ambiguities/duplicates rejected. No guarantee that the actual files match an inventory.

    cargo run --locked -- old.json new.txt
    cargo run --locked -- old.json new.txt --include-names --report new-report.json
    cargo run --locked --features gui -- --gui

Tests: cargo test --locked --all-features. MIT. GUI builds in cloud; visible window and Windows runtime unverified.

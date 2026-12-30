# TomlTreeCheck
[Русский](README.ru.md)
Native Rust/egui local TOML syntax and tree inspection. Uses TOML parser; root/table/array/scalar type counts, paths as segments incl array indices opt-in. Scalar values never exported, parser error details hidden. Key names may still be sensitive. 1 MiB UTF-8/20k nodes/depth64/key1024 bytes; no evaluation or edits. New-only report.

    cargo run --locked -- settings.toml --include-paths
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

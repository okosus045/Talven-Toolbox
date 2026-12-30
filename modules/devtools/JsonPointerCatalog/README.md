# JsonPointerCatalog
[Русский](README.ru.md)
Native Rust/egui local strict JSON pointer/type catalog. Root empty pointer, RFC6901 ~0/~1 escaping, array indices. Type counts always, paths opt-in (may reveal key names), no scalar values. Duplicate decoded keys and reserved parser markers rejected. 2 MiB UTF-8/100k nodes/depth64/key4096 bytes; max20k pointer details/2048 bytes each/8 MiB total, longer omitted (not truncated). New-only report.

    cargo run --locked -- records.json --include-paths
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

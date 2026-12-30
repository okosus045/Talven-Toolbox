# JsonObjectKeySort
[Русский](README.ru.md)
Native Rust/egui local strict JSON sort: rejects duplicate decoded keys anywhere, then recursively orders object keys lexicographically, leaves array order, arbitrary-precision JSON numeric representation. Pretty/compact output changes formatting and escaping. Reserved JSON parser marker keys refused conservatively. Not RFC8785 canonicalization or signature format. Summary no scalar values; explicit new copy contains original values. 2 MiB UTF-8/100k nodes/depth64/key4096 bytes/output16 MiB.

    cargo run --locked -- file.json --compact
    cargo run --locked -- file.json --output sorted.json --confirm-sort
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

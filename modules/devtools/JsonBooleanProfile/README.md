# JsonBooleanProfile
[Русский](README.ru.md)
Native Rust/egui local strict JSON aggregate boolean/null profile by structured field path. Array positions collapsed to ArrayItem, distinct from object key strings; aggregate true/false/null/other counts at same field. Missing fields are not counted as null. No raw values or default key names; paths opt-in. Duplicate decoded keys and reserved parser markers refused. 2 MiB/100k nodes/depth64/25k groups/16 MiB group-path budget; optional paths up to1024 bytes, 8 MiB total. New report only.

    cargo run --locked -- records.json --include-paths
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

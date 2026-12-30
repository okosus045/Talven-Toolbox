# JsonStringLengthProfile
[Русский](README.ru.md)
Native Rust/egui nested JSON string-value lengths (keys excluded), UTF-8 bytes or Unicode scalars, fixed histogram, nearest-rank P50/P95/P99, 20 longest positions. Raw values never shown, JSON pointer paths opt-in (may reveal key names; long paths omitted). Duplicate keys and parser-reserved markers refused. 2 MiB UTF-8/100k nodes/depth64/key4096 bytes. No edits, report new-only.

    cargo run --locked -- records.json --bytes --include-paths
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

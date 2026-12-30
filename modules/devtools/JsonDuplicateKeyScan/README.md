# JsonDuplicateKeyScan
[Русский](README.ru.md)
Native Rust/egui local strict JSON duplicate-key scan. Detects repeated decoded keys within each object, including escaped equivalent names and nested arrays/objects; reports first/repeated line and byte column. Keys/object path opt-in, no scalar values or parser error snippets. Syntax checked separately after bounded walk. 2 MiB UTF-8/100k nodes/depth64/key4096 bytes/20k details; optional paths over 1024 bytes omitted and displayed keys truncated to 256 chars. New-only report, no edit.

    cargo run --locked -- report.json --include-paths
    cargo run --locked --features gui -- --gui

Exit 0 no duplicates, 1 repeated keys, 2 invalid/limit error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

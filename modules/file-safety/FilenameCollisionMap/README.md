# FilenameCollisionMap
[Русский](README.ru.md)
Native Rust/egui hypothetical string collision groups from explicit pasted/list names. Exact, Unicode full casefold, NFC, NFC+fold, Windows-like (normalize slash and trim periods/spaces per component + NFC/fold). Real filesystem case policies differ; not actual path validation. Records by line numbers; names opt-in. 2 MiB UTF-8/20k nonempty rows/1024 bytes each. No file discovery or renames, report new-only.

    cargo run --locked -- names.txt --mode windows-like
    cargo run --locked --features gui -- --gui

Exit 0 no groups, 1 collision, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

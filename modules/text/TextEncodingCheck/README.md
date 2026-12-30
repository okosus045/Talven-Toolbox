# TextEncodingCheck
[Русский](README.ru.md)
Native Rust/egui strict decoding audit for UTF-8 BOM, UTF-16LE/BE BOM, no-BOM UTF-8 candidate. Invalid sequences/surrogates rejected; UTF32 BOM explicitly unsupported, no guessing legacy encoding or BOM-less UTF16. NUL count, decoded length, no text in report. No-BOM UTF8 validity not proof of intended encoding or text file. Explicit new UTF-8 conversion removes BOM; private visible content remains. 8 MiB guarded local file; no original changes.

    cargo run --locked -- file.txt
    cargo run --locked -- file.txt --output utf8.txt --confirm-conversion
    cargo run --locked --features gui -- --gui

Exit 0 valid candidate, 1 invalid/unsupported, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

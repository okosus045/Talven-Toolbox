# TextPrefixSuffixSearch
[Русский](README.ru.md)
Native Rust/egui selected local UTF-8 literal line prefix/suffix search. Both supplied = AND. Optional trim/lowercase; CRLF/LF/CR lines. Counts and line positions (20k details), explicit preview first 100 matches up to 1024 scalars, controls sanitized. New report metadata only even with preview. No original changes. 4 MiB/100k lines, prefix/suffix512 bytes. For sensitive terms use GUI to avoid shell history.

    cargo run --locked -- file.txt --prefix INFO --suffix done
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

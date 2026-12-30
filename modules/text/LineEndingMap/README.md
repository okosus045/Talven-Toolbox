# LineEndingMap
[Русский](README.ru.md)
Native Rust/egui read-only line-ending histogram for explicitly selected local UTF-8 files. LF, CRLF, lone CR, mixed, no endings, final newline and unavailable status. Reads contents to count endings but no text or paths in results; indexes refer to selected order. No writes or normalization. 1–64 files, 4 MiB/file, 64 MiB total, NUL/non-UTF8 rejected, symlink/reparse/hardlink guarded. No recursive discovery.

    cargo run --locked -- file1.txt file2.txt
    cargo run --locked --features gui -- --gui

Exit 0 available, 2 unavailable/error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

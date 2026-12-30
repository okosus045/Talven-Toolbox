# ChapterDesk (Rust)
Native desktop and CLI for editing and validating chapter timestamps you authored. Rust/egui, no Python. No audio/video retrieval, playback, generation, uploading or media access.

- Paste your own chapter text or choose a UTF-8 file; one timestamp and nonempty title per line. Blank lines ignored.
- Accept `mm:ss` (including minutes above 59) or `hh:mm:ss` (minutes and seconds 00–59). Canonical export uses mm:ss below one hour and hh:mm:ss otherwise. Time digits are ASCII.
- Check strict increasing timestamps, duplicates (including equivalent formats), optional zero start and optional recording duration: chapter starts must be strictly before its end.
- Native editor with parsed list, selected-row add/replace/remove, highlighted validation issues and original line numbers. Review before export.
- Explicit new UTF-8 chapter text or JSON export. JSON includes start seconds, end seconds derived from next chapter or supplied duration, or null for unknown final end. Existing files are never overwritten.
- Up to 128 KiB input file, 100,000 characters, 2,500 lines, 500 chapters, title 300 characters and timestamps up to 999:59:59. No network, clipboard monitoring or automatic file collection.

## Build and use
Current stable Rust:
```sh
cargo build --release
cargo run --release
cargo run --release -- check --file examples/synthetic.txt --require-zero --duration 01:10:00
cargo run --release -- check --file examples/synthetic.txt --require-zero --duration 01:10:00 --export-text new-chapters.txt
cargo run --release -- check --file examples/synthetic.txt --duration 01:10:00 --export-json new-chapters.json
cargo test --no-default-features
```
CLI-only without GUI dependencies: `cargo build --release --no-default-features`. Executable `target/release/chapterdesk` (Windows: `.exe`). Linux GUI uses X11/OpenGL and file dialog integration via desktop portal. No prebuilt installer included. GUI defaults to requiring zero; CLI requires `--require-zero` explicitly. `--stdin` is an alternative to `--file`. Check prints only chapter count and errors, not titles. Exports intentionally include your titles.

Use your own authored chapter lines. This is purely timestamp validation; it does not confirm whether chapters match actual media, and does not apply any platform-specific upload rules. Example titles are fictional.

[Русский README](README.ru.md) · [MIT](LICENSE)

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ChapterDesk-0.2.0-native-source.zip)

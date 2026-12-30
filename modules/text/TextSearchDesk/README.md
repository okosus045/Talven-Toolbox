# TextSearchDesk 0.2.0
Native Rust migration of the offline literal-search utility. No Python runtime or persistent index.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- gui
    cargo run --features gui -- gui --lang ru
    cargo run -- search ./project "example" --ignore-case
    cargo run -- search ./project "example" --snippets --export report.json
    cargo test --all-features

The optional egui desktop UI accepts an explicit local folder path and query, supports case folding, local snippet opt-in, background search/Stop, result scrolling and a new-only metadata export path. The default CLI build is headless. No external service, background monitoring, or source edits.

The scanner searches allowed text/code file types; UTF-8/BOM and UTF-16 BOM accepted, binary/UTF-32 rejected. Unicode case folding, literal match, one matching result per line. Defaults: 1 MiB/file, 32 MiB/scan, 500 result rows, 20,000 entries, depth 32. CLI limits up to 4 MiB/file, 128 MiB/scan and 5000 rows; cancellation checked between reads/lines. Hidden/dependency/secret-looking names, recognized provider-token prefixes, links, special files and hardlinks are skipped. Unsupported names/encodings and unreadable files are counted. The exclusions are heuristics, not comprehensive secret detection. No guarantee against concurrent hostile filesystem changes; use stable local folders.

Reports include relative filenames and line numbers only, no query, absolute source path or snippet even when local snippets enabled. Names may be sensitive; review before sharing. Explicit new output only; no overwrite. Windows UNC paths rejected. CLI status: 0 complete, 1 limits/partial, 2 error.

MIT.

After release build, run the executable directly: target/release/textsearchdesk gui (Windows: textsearchdesk.exe gui).

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](TextSearchDesk-0.2.0-native-source.zip)

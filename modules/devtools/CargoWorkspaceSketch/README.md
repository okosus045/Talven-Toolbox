# CargoWorkspaceSketch

Literal relative ASCII member paths, one per line; validate duplicates and case collisions, warn about nested member paths. No glob expansion, filesystem validation or execution. JSON report includes generated TOML text.

## Run

Rust stable, native eframe desktop (no browser), local file input or pasted text.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features

Option: --option 2 (Resolver (1, 2, 3)).

Bounded UTF-8 input; no network, writes only explicit new report; existing files refused. Errors exit nonzero. GUI compilation tested on Linux; live interaction/Windows/macOS not verified. MIT. [Русский](README.ru.md)

# TextTokenCounter

UTF-8 bytes, Unicode scalar values, extended grapheme clusters, Unicode word boundaries, whitespace fields, LF/CRLF lines and nonblank lines. Not an LLM token estimator. No input text in report.

## Run

Rust stable, native eframe desktop (no browser), local file input or pasted text.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features



Bounded UTF-8 input; no network, writes only explicit new report; existing files refused. Errors exit nonzero. GUI compilation tested on Linux; live interaction/Windows/macOS not verified. MIT. [Русский](README.ru.md)

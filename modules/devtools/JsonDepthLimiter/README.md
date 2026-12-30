# JsonDepthLimiter

JSON object member paths use sorted ordinal slots, not names; no values exposed. Root depth zero. Duplicate keys rejected; parser recursion limit applies.

## Run

Rust stable, native eframe desktop (no browser), local file input or pasted text.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features

Option: --option 8 (Depth threshold (0–100)).

Bounded UTF-8 input; no network, writes only explicit new report; existing files refused. Errors exit nonzero. GUI compilation tested on Linux; live interaction/Windows/macOS not verified. MIT. [Русский](README.ru.md)

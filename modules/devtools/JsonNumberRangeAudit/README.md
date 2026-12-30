# JsonNumberRangeAudit
[Русский](README.ru.md)
Native Rust/egui bounded strict JSON number interoperability audit. Integer lexemes compared against i64/u64 and ±(2^53−1), decimal/exponent precision review and binary64 overflow/zero underflow indicators. Negative numbers flagged outside unsigned; decimal warning not proof of loss. Arbitrary-precision parser, duplicate decoded keys and reserved parser markers refused. No number values output, structural paths opt-in/truncated. 2 MiB UTF-8/100k nodes/depth64/20k details. New report only.

    cargo run --locked -- records.json --include-paths
    cargo run --locked --features gui -- --gui

Exit 0 no flags, 1 flags, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

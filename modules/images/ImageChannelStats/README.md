# ImageChannelStats

[Русский](README.ru.md)

Local single-frame PNG decoded to RGBA8: four 256-bin histograms, means and alpha counts. 32 MiB, 24 MP, 8192 side; alpha-zero RGB included, 16-bit converted to 8-bit, no color management reference measurement. No OCR, uploads, metadata output or modifications.

Build with stable Rust: `cargo build --release --locked`. Default native GUI with no arguments. CLI: `cargo run --locked --no-default-features -- examples/synthetic.png`. Tests: `cargo test --locked --no-default-features`. MIT.

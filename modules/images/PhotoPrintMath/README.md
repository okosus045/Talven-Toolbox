# PhotoPrintMath

[Русский](README.ru.md)

Calculate effective image PPI for physical print dimensions in mm, target pixel counts and print size at target PPI. Aspect difference is informational; no quality guarantee. Printer device DPI differs from image PPI.

Build with stable Rust: `cargo build --release --locked`. Default native GUI with no arguments. CLI: `cargo run --locked --no-default-features -- 1200 1800 --mm 101.6 152.4 --ppi 300`. Tests: `cargo test --locked --no-default-features`. MIT.

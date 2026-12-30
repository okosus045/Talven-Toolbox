# ImageAspectPlanner

[Русский](README.ru.md)

Integer contain/cover size, centred padding/trim, reduced aspect and maximum integer enlargement that fits. Pixel rounding is explicit; geometry only, no input files.

Build with stable Rust: `cargo build --release --locked`. Default GUI opens with no arguments. CLI: `cargo run --locked --no-default-features -- 640 480 1920 1080`. Tests: `cargo test --locked --no-default-features`. No network or original-file modifications. MIT.

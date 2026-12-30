# VideoCropPlanner

[Русский](README.ru.md)

Plan aspect crop/letterbox for an explicit local still image or dimensions. Integer rectangles are left/top inclusive, right/bottom exclusive. Custom output size, preset ratios, focal sliders and direct drag overlay; exact_aspect identifies integer rounding. Only an explicit local still may be rendered/exported. JPEG, PNG, BMP, WebP, TIFF, single frame, maximum 32 MiB/24 MP/16384px per side; alpha composited against black. Metadata stripped in new PNG. No video or audio processing. Input link skipped.

Example: `cargo run --locked --no-default-features -- plan --size 1920 1080 --output 1080 1920 --focal 0.5 0.5` or `... plan --image examples/synthetic-landscape.png --output 320 480 --preview new.png`.

## Build

Stable Rust: `cargo build --release --locked`. Default native egui GUI opens with no arguments. CLI-only: `cargo build --release --locked --no-default-features`. Tests: `cargo test --locked --no-default-features`; fixtures are synthetic and silent where applicable. No source media is overwritten. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](VideoCropPlanner-0.2.0-native-source.zip)

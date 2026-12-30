# ContrastLens 0.2.0
[Русский](README.ru.md)
Native Rust opaque sRGB contrast workspace. WCAG AA/AAA threshold comparisons, actual 8-bit HSL suggestions, swap and color picker, editable text preview, 2–24 color pair matrix and copy controls. No Python or browser required. Decisions use unrounded ratios. This is not a full accessibility audit.
- Desktop: `cargo run --release -- --gui`
- CLI: `cargo run --release --no-default-features -- check "#777" "#fff" --json`
- Palette: `cargo run --no-default-features -- palette "#000" "#fff" "#777" --target 4.5 --json`
- Tests: `cargo test --locked`
Native GUI requires graphics/display; no network or data collection. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ContrastLens-0.2.0-native-source.zip)

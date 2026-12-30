# LabelSheet 0.2.0 — Rust native port
[Русский](README.ru.md)
Design printable A4 or US Letter labels locally using exact millimetre geometry. Native egui desktop preview and CLI, SVG/PNG export without Python. Rust stable/Cargo; dependencies at build time, offline runtime.
```sh
cargo run -- --gui
cargo run --no-default-features -- --label "Shelf A" --label "Shelf B" --output labels.svg
cargo run --no-default-features -- --paper Letter --rows 5 --columns 2 --label "Sample" --output labels.png
cargo run --no-default-features -- --stdin --output labels.svg
cargo test --no-default-features --locked
```
GUI: enter one label per line, paper/rows/columns/margin/gap/padding/font/DPI settings, Preview. Orange outline marks potential overflow. Explicitly approve clipping for overflow or adjust layout; extra labels block export. New SVG/PNG only, no overwrite. Output includes entered label text; review before sharing. CLI without output prints geometry/count/overflow only, no label text.
A4 210 × 297 mm; Letter 215.9 × 279.4 mm; margins/gaps/padding in mm, font size 4–72 pt, DPI 72–300. Up to 300 cells/labels and 1000 chars/label. Invalid controls/invalid XML characters rejected, tabs/newlines in explicit label normalized to spaces. SVG physical dimensions/viewBox and cell clipping, escaped literal label text; PNG rounded pixel dimensions and pHYs DPI metadata, rasterized and clipped in cell. System font selection from known local DejaVu Sans, Segoe UI or Arial paths, no bundled/embedded fonts, no network retrieval. PNG requires an available font; SVG/assessment fallback conservative width estimate. ab_glyph does basic glyph positioning/kerning, not complete complex-script shaping; metrics/viewer fallback/glyph coverage may differ; review exported sheet before printing. GUI preview shows geometry, not an exact font rendering guarantee. Print actual size / 100%, verify ruler and printer nonprinting margins. No print commands, network, automatic clipboard reads, upload, tracking or source modifications.
Linux: 24/24 synthetic checks, actual CLI, PNG pixels/DPI and Cyrillic ink confirmed; native GUI feature cargo check passed. Live GUI/Windows/macOS unverified, no actual printing. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](LabelSheet-0.2.0-native-source.zip)

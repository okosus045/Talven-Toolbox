# PhotoContactSheet 0.2.0
[Русский README](README.ru.md)

Native Rust desktop and command-line utility for selecting, arranging and printing local images. No upload or source modification. Select individual files or an explicit directory (recursive optional), arrange, remove, preview pages, fit or cover crop, choose A4/Letter preset/custom pixels, rows/columns/margins/gaps, optional basename labels, export a single new PNG. Missing images have generic placeholders; saving them requires explicit approval. Preview worker supports cancellation between image operations; saving may complete if already begun.

```sh
cargo run --release -- --gui
cargo run --release -- one.png two.jpg --rows 2 --cols 2 --output sheet.png
cargo run --release -- --folder photos --recursive --preset "A4 landscape" --mode cover --page 2 --output page2.png
cargo test --no-default-features --locked
```

CLI only: build with `--no-default-features`. A maximum of 200 images, 100 cells/page, 10,000 directory entries, recursion depth 16, 24MP and 12,000 pixels/side for source/page, 128MiB/source. Folder scan skips links/junctions and may be incomplete. Static JPEG, PNG, GIF, WebP, BMP, TIFF; AVIF and other Pillow formats unavailable in native version. EXIF orientation applied, transparent pixels composited white, no ICC color calibration. PNG contains only displayed RGB, no copied EXIF/GPS/text/ICC/DPI; optional basename labels can expose private names. Labels use known local DejaVu Sans/Segoe UI/Arial fonts, without complex shaping, and fail closed if unavailable. Full page cached in GUI then resized for preview; export uses those same pixels. Choose intended paper and fit-to-page in print dialog; printers have different margins.

New-only exports refuse overwrite; interrupted writes can leave incomplete newly created files (never remove uncertain files). Use trusted stable source folders; not a malicious-image sandbox. No background scan. MIT; dependencies separately licensed. Linux tests and GUI compile; actual interactive GUI/Windows/macOS not verified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PhotoContactSheet-0.2.0-native-source.zip)

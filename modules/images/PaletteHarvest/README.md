# PaletteHarvest 0.2.0
[Русский README](README.ru.md)

Native Rust GUI and CLI for extracting palettes from local raster images. Choose image, alpha cutoff and color count, extract with deterministic alpha-weighted RGB median cut, inspect image on checkerboard, weighted coverage bar and swatches, edit colors (original cluster share retained), explicitly copy selected HEX, export new JSON/SVG/ASE. No upload, source modification, automatic clipboard read, or default path/metadata in exports.

```sh
cargo run --release -- --gui
cargo run --release -- image.png --colors 8 --alpha-min 64 --json --output palette.ase
cargo test --no-default-features --locked
```

CLI only build: `--no-default-features`. 256MiB maximum input, 60MP and 30,000 px/side, at most 65,536 nearest-neighbor samples and 24 colors. Static JPEG/PNG/GIF/WebP/BMP/TIFF only; animations/multipage rejected; EXIF orientation applied. No ICC calibration or original metadata/raster in exports. Shares estimate alpha-weighted sampled cluster coverage, not exact pixel frequency or physical color; edited colors retain original share. SVG generated swatches only; ASE binary structure tested, third-party import not verified. New-only exports; failed write can leave incomplete new file, existing files never overwritten. Not a malicious-image sandbox. MIT. Linux tests and GUI compile; interactive desktop/Windows/macOS not verified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PaletteHarvest-0.2.0-native-source.zip)

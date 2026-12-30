# ColorVisionPreview 0.2.0
[Русский README](README.ru.md)

Local native Rust GUI and CLI for design review: compare original visible pixels with approximate protan (L), deutan (M), or tritan (S) model. Amount 0–100% interpolates identity with one published endpoint in linear RGB. **Not a medical test, diagnosis, exact view of anyone's vision, or proof of accessibility.** Real user testing and redundant visual cues matter.

```sh
cargo run --release -- --gui examples/palette.png
cargo run --release -- examples/palette.png --mode protan --amount 100 --output protan-demo.png
cargo test --no-default-features --locked
```

Select image, mode and amount, render, compare equal fitted panes, optionally export full-size new RGB PNG. Settings changes invalidate results; cancel checks between bounded pixel chunks (decode/PNG encoding can finish first). GUI caches full result; preview is downsampled display. CLI only build: `--no-default-features`. Legacy `--backend auto` and `scalar` select the Rust implementation; NumPy no longer used.

Numerical endpoints: [Machado, Oliveira & Fernandes (2009), DOI 10.1109/TVCG.2009.113](https://doi.org/10.1109/TVCG.2009.113); values cross-checked in original project's documented [colorspace tables](https://colorspace.r-forge.r-project.org/reference/cvd.html). Interpolation is NOT full physiological severity model. Standard sRGB transfer functions, matrix in linear RGB, clip and encode. Input 400MiB / 24MP / 12,000 px per side, static JPEG/PNG/GIF/WebP/BMP/TIFF; EXIF orientation applied, transparent pixels flattened white. No ICC calibration, not malicious-image sandbox. No upload or input modifications; exports only visible pixels (can contain private details), no copied metadata. Exclusive new PNG creation; write failures can leave incomplete new files, never delete an uncertain file. MIT. Linux tests and GUI compile; actual interactive GUI/Windows/macOS unverified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ColorVisionPreview-0.2.0-native-source.zip)

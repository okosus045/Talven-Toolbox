# ScreenDiff 0.2.0
[Русский README](README.ru.md)

Native Rust GUI and CLI for **visual pixel differences**, not semantic/legal review. Choose two local images, compare, view before/after/heatmap. Strict size match by default; explicit approximate Lanczos resize of B is not registration or content matching. Threshold 0 compares exact decoded visible RGB; mark only max absolute channel delta > threshold. Mean/max over all pixels. Occupied tiles (8–128, default 32) grouped by 8-neighbor adjacency; region bounds and counts exact within each tile group, not object recognition. Select region to outline or focus crop. GUI lists first 1500; JSON contains all.

```sh
cargo run --release -- --gui
cargo run --release -- examples/before.png examples/after.png --report report.json --heatmap heat.png
cargo run --release -- first.png second.png --align resize-second --threshold 8 --tile 32
cargo test --no-default-features --locked
```

Synthetic example expected 4,741/547,200 changed pixels, two regions. CLI-only build `--no-default-features`. Background comparison, cancellation between bounded operations; new-only report/heatmap. JSON no source paths, metadata or image pixels. Heatmap contains dimmed reference A and may reveal sensitive content; not redaction. Source files untouched, no upload. 400MiB / 24MP / 12,000 px per side per image. Static JPEG/PNG/GIF/WebP/BMP/TIFF only, EXIF orientation, white alpha compositing, no ICC calibration. Rust image crate Lanczos resizing/grayscale may differ slightly from Pillow; strict RGB compare exact. Not malicious-image sandbox. Output write failure may leave incomplete new file; no overwrite. A visual match does not prove file identity or authenticity. MIT, Linux tested/GUI compile; Windows/macOS and interactive GUI unverified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ScreenDiff-0.2.0-native-source.zip)

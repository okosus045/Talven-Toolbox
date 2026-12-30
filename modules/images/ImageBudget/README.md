# ImageBudget 0.2.0 — Rust native port
[Русский](README.ru.md)
Local static image conversion under an exact encoded byte budget, actual decoded verified preview and new-only export. Native egui desktop + CLI; no Python runtime, uploads, network, or original file changes. Rust stable/Cargo; dependencies during build, offline runtime.
```sh
cargo run
cargo run --no-default-features -- preview --input picture.png --format jpeg --target-kib 500 --matte '#ffffff'
cargo run --no-default-features -- convert --input picture.png --format jpeg --target-bytes 500000 --output result.jpg --matte '#ffffff'
cargo run --no-default-features -- convert --input picture.png --format png --target-kib 250 --keep-dimensions --output result.png
cargo test --no-default-features --locked
```
GUI choose source, JPEG/PNG, target KiB, max dimensions and JPEG quality min/max, optional explicit matte and metadata retention, calculate verified preview then save exact bytes. Private worker process with 45-second timeout, cancellation GUI / Ctrl-C. CLI preview prints aggregate JSON only; convert new matching .jpg/.jpeg/.png. Existing files never overwritten, failure may leave partial new output, no automatic deletion of user paths. --target-kib or --target-bytes (1 KiB=1024 bytes), 1 byte–32 MiB; --max-width/--max-height 1–8192; --keep-dimensions; --quality-min/--quality-max 1–95 default35–95; --matte #RRGGBB; --keep-metadata.
Real encoded-byte bounded binary search JPEG, best tested quality (not global optimum or exact Pillow quality equivalent); native baseline encoder differs from Pillow progressive/optimized output. If no tested quality fits, proportional Lanczos downscale from oriented pixels, up to 14 attempts. PNG lossless resultant pixel buffer, no quantization. No enlargement. Actual byte size and internal SHA-256 verified worker/parent/save, dimensions/format checked; impossible targets fail. Input metadata signature rechecked; concurrent changes can evade metadata detection.

Static JPEG/PNG/WebP/BMP/GIF/TIFF, reject multi-frame/animated container evidence before decoding. EXIF orientation applied, alpha preserved PNG, JPEG transparent pixels require explicit matte. 16-bit grayscale PNG no resize/depth reduction; unsupported high-depth modes refused. Metadata stripped default incl EXIF/ICC and source DPI/text; structural encoder metadata remains. Explicit keep may retain private EXIF/GPS, supported compatible ICC and recognized JFIF/PNG DPI when possible (not every tag/chunk, orientation normalized). No ICC-managed conversion; colors may differ. 
Bounds 48 MiB input, 25M pixels, 8192 side, 32 MiB output, native decoder resource limits. Private temporary worker directory, removed after verified bytes loaded; abrupt interruption may leave files. No hardened decoder sandbox claim. 0 success, 2 error/timeout, 130 cancellation.
Linux: 28/28 synthetic core/CLI/worker checks, real JPEG/PNG conversion, exact bytes, alpha/palette/transparency, EXIF and DPI metadata, 16-bit, timeout/cancel and tamper rejection. Default GUI feature cargo check passed; live GUI/Windows/macOS unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ImageBudget-0.2.0-native-source.zip)

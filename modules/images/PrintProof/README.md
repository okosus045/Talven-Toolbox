# PrintProof 0.2.0 — Rust native port
[Русский](README.ru.md)
Preview selected raster image on computed paper, detect cropping/low effective DPI, optionally export a new PNG. Native egui window, CLI; no Python runtime, printing, network, printer settings or original modifications. Rust stable/Cargo; dependencies at build time, offline runtime.
```sh
cargo run -- gui
cargo run --no-default-features -- layout 2400 1600 --paper A4 --orientation landscape --mode fit
cargo run --no-default-features -- layout 1200 800 --paper Letter --mode fill --margins 10 5 10 5 --json
cargo run --no-default-features -- preview photo.jpg --paper A4 --mode fill --output preview.png
cargo run --no-default-features -- preview image.png --paper 4x6 --mode actual --source-dpi 300 --preview-dpi 144 --no-guides --output page-preview.png
cargo test --no-default-features --locked
```
GUI side-by-side source/page previews, paper/orientation/mode/margins/source DPI/preview DPI/guides, computed metrics and new-only PNG export. Fit fully contains; Fill fills and center-crops surplus; Actual uses explicitly assumed source DPI (default 300), not metadata or printer measurements. A3/A4/A5/Letter/Legal/4x6/5x7 portrait/landscape, top/right/bottom/left mm margins, visible source crop, retained area, effective DPI and scale. Warnings below 150/300 effective DPI, physical enlargement, crop and zero-margin assumptions. Mathematical geometry exact before pixel rounding. Raster preview 36–144 DPI independent of source DPI; fractional visible-source bilinear sampling with white alpha composition, no oversized off-paper raster. Dashed guides red when cropped. Renderer differs from Pillow's Lanczos but computed geometry unchanged. Preview PNG DPI metadata, no source metadata. Existing files never overwritten, failed write can leave partial new output; no automatic deletion.

Supported static JPEG/PNG/WebP/BMP/GIF/TIFF; EXIF orientation applied, multi-frame/animated containers rejected. Input 256 MiB files, 60M pixels, 30k each side, preview 10M pixels. Native image decoder limit settings and header validation, not a hardened sandbox. No ICC-managed output, PDF/vector, printer discovery or printing. Actual printer margins, driver scaling, ink, color and calibration not measured; verify physical settings separately. 
Linux: 21/21 synthetic tests including actual CLI, geometry, alpha composition, EXIF orientation and animation rejection; native GUI feature passed cargo check. Live GUI/Windows/macOS unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PrintProof-0.2.0-native-source.zip)

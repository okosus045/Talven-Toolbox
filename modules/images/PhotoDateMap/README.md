# PhotoDateMap

[Русский](README.ru.md)

Local EXIF capture-month timeline with optional UTC filesystem-modified fallback. Aggregated reports exclude paths, filenames, GPS, exact capture time, device IDs and offsets.

EXIF camera wall time only, malformed or absent offset is unknown; optional recursive scan and modified fallback. JPEG, PNG, WebP, BMP and TIFF headers; classic TIFF EXIF fields only. Up to 64 MiB/32 MP per image. Date scan reads header and metadata without full pixel decode; selected preview decodes bounded pixels.

## Build and run

Stable Rust: `cargo build --release --locked`. Default native egui GUI opens with no arguments; choose folder, scan/cancel, select result for local thumbnail, export only to a new file. CLI-only: `cargo build --release --locked --no-default-features`.

```sh
cargo run --locked --no-default-features -- scan ./examples/synthetic_photos --report new-report.json
```

No network, no upload, no changes to input photos. Local folder selection only; symlinks/reparse points skipped, scanner capped at 2,000 candidate files and 20,000 entries. Cancellation checked between files and comparisons; an active decoder may finish first. Synthetic examples only. Tests: `cargo test --locked --no-default-features`. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PhotoDateMap-0.2.0-native-source.zip)

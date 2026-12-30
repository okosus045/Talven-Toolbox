# MetaScrub · 0.2.0
[Русский](README.ru.md)

Native Rust/egui local metadata presence audit for PNG/JPEG/WebP, with verified fresh PNG export. No upload or original mutation.

    cargo run --locked --features gui -- --gui
    cargo run --locked -- photo.jpg --json --report presence.json
    cargo run --locked -- photo.jpg --output-png clean.png --confirm-conversion

Native GUI shows normalized RGBA8 thumbnail and known information/EXIF/text labels, unknown counts, GPS IFD presence or unknown. Neither metadata values nor arbitrary custom labels nor input path appear in reports. Source dimensions, decoded dimensions, source bytes and normalized pixel SHA-256 are included. A technical image fingerprint can identify a matching image. Review reports before sharing. Presence parsing is conservative (PNG chunks; JPEG pre-scan application markers; WebP chunks; standard EXIF IFD and nested EXIF tag IDs). Unknown metadata can exist; absence of listed tags is not proof of no metadata. Orientation is applied internally; no orientation value exported.

Export requires explicit confirmation, creates new .png only, encodes normalized RGBA8 pixels without inherited metadata, checks the encoded signature, all CRCs/order/extent and IHDR/IDAT/IEND-only allowlist, decodes again and compares normalized RGBA SHA-256 before exclusive publication. Temporary new file is persisted without replacement, not an in-place rewrite. Original JPEG/WebP compressed bytes, bit depth, ICC/color calibration are not preserved. Visible faces, addresses, text or private details encoded in pixels remain. Preview is not color-managed.

Input cap 128 MiB, 40M pixels and 20k pixels per side, 100k chunks/segments, bounded EXIF traversal, ordinary single-link local files only. Reject known animated/multi-picture containers; not a general image sanitizer or vulnerability scanner. Cancellation is cooperative around decoder/encoder and verification; a decode can take time. New report/output paths only. GUI compiled and linked; visible window and Windows/macOS runtime not tested here.
Synthetic test fixtures: cargo test --locked --all-features. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](MetaScrub-0.2.0-native-source.zip)

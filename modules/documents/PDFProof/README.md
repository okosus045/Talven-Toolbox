# PDFProof 0.2.0
Native Rust desktop and command-line local PDF structural metadata audit. No page rendering, text extraction, OCR, script execution, attachment extraction, viewer launch, upload, or modification. The file picker and report export require explicit selection.
[Русский README](README.ru.md)

    cargo run --release -- --gui
    cargo run --release -- document.pdf --timeout 45
    cargo run --release -- document.pdf --json --output audit.json
    cargo test --no-default-features

It reports header/version, EOF, startxref and trailing bytes, page count and first 500 pages' inherited MediaBox/CropBox, UserUnit, rotation and displayed orientation; standard metadata key presence (never values), custom key count, XMP entry, and fixed attachment/action indicators from bounded reachable dictionary graph. Reports use no source path, custom metadata names or script/attachment content. Exit 0 completed with no risk; 2 partial or risk; 1 input/worker/output error. Explicit JSON export is new-only; failed writes can leave a partial new file.

The parser uses lopdf 0.36. Encryption name markers (including escaped names) prevent parsing; this conservative prefilter may flag strings or other non-encryption occurrences. It never prompts for passwords. Isolated same-executable worker has 64 MiB input, 4 MiB output, 1–90 second wall timeout, cancellation, optional Unix 768 MiB address-space and CPU limits, 100,000 graph nodes/depth128, bounded page tree. Compressed structural streams may be automatically decoded by the parser, not page contents or attachments. Worker isolation is not a security sandbox; Windows memory is not globally capped. Parser diagnostic count unavailable (null). Lopdf may tolerate malformed files; markers and successful parsing are not an integrity, malware, print or PDF standards guarantee. Some indicators can be missed. Use trusted PDFs; do not intentionally test malicious documents. No network access.

Native GUI includes Overview, Pages, Findings and cancel controls. CLI and core verified with synthetic PDFs on Linux; GUI compile checked, visual and Windows launch not yet verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PDFProof-0.2.0-native-source.zip)

# ReceiptDesk 0.2.0
Native Rust GUI and CLI for locally reviewing receipt images with optional Tesseract OCR. No cloud, account, transaction submission, purchases, receipt edits or permanent OCR index.
[Русский README](README.ru.md)

    cargo run --release -- gui
    cargo run --release -- inspect examples/synthetic-receipt.png
    cargo run --release -- inspect examples/synthetic-receipt.png --lang eng --context
    cargo run --release -- export reviewed.csv --row 2026-01-15 24.50 USD
    cargo test --no-default-features

Select a local PNG/JPEG/WebP/BMP/TIFF, see clean preview, optionally run OCR, select unverified date/total/currency candidates, manually confirm/replace/remove rows, then explicitly export new CSV. Manual review works without OCR. Context is only visible when selecting a candidate in GUI, or --context explicitly prints source lines (may be sensitive). No merchant names, receipt paths, payment identifiers, image bytes, raw OCR or source-line context are included in CSV: only independently confirmed ISO date, nonnegative decimal amount and explicit currency. 1–2000 rows. Existing files not overwritten; failed write can leave partial new file.

Install trusted local Tesseract yourself, in absolute PATH directory; local language data required (eng, rus+eng, etc). No installation/download by app. 24 MiB input, 16M pixels, max side 32768, image decoder allocation request limit 160 MiB, first frame/page, orientation applied, bounded separate worker and clean RGB PNG max 3000×3000, max 30 MiB. OCR receives only clean image bytes via stdin, no source path. Own child process with bounded stdout 100,000 bytes, stderr discarded, cancellation and timeout (CLI default 30 s incl decode; GUI each operation 30 s). The image worker has optional Unix address-space/CPU cap; neither decoder isolation nor Tesseract is a sandbox, and OCR process memory is not globally capped. Only trusted images and trusted PATH.

Heuristics (unverified) English/Russian total labels, dates, currency tokens; ambiguous dates show both interpretations, no century inferred, ambiguous dollar/yen symbols need explicit currency. Negative amounts and >2 decimal places unsupported. Multi-number totals and obvious tax/subtotal/change/discount rows skipped. OCR can miss/misread; this CSV is not an authoritative financial record. Verify against original. Clearing is not secure memory erasure.

Linux real CLI and synthetic fixture; optional Tesseract 5.5.0 with eng language tested locally, native GUI compilation verified. Visual GUI and Windows unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ReceiptDesk-0.2.0-native-source.zip)

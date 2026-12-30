# Validation
- Python 3.12.16 / Pillow 13.0.0 / local Tesseract 5.5.0 (eng), Linux.
- 15/15 tests passed, including actual OCR on a generated fictional receipt, expected date 2026-01-15 and total 24.50 USD, unchanged source SHA256, context omitted by CLI default, review validation, exclusive CSV output, cancellation before OCR, limits and ambiguous dates.
- Wheel built offline and installed to an isolated temporary directory; installed module ran OCR successfully.
- GUI imported and compiled; no live display available in cloud, no Windows visual/runtime claim. No standalone executable built.

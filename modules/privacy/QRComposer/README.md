# QRComposer 0.2.0
Native Rust GUI and CLI QR creator for explicitly entered public text, HTTP/HTTPS URL or vCard contact. Uses qrcodegen locally with UTF-8 ECI 26. No link opening, account/contact imports, telemetry, upload, or network encoding service.
[Русский README](README.ru.md)

    cargo run --release -- --gui
    cargo run --release -- text "Public example" --output example.png
    cargo run --release -- url "https://example.com/public" --error Q --quiet-zone 4 --scale 8 --output example.svg
    cargo run --release -- contact --name "Public Example" --email "public@example.com" --json
    cargo run --release -- text "Hello" --preview
    cargo test --no-default-features

Choose Text/URL/Contact, ECC L/M/Q/H, quiet zone 4–16 modules, scale 1–24 px/module, Generate QR, preview, export PNG or SVG to explicit new file. Export never overwrites; if a write fails a partial new file may remain. PNG grayscale black/white; SVG fixed geometry only, not text or script. JSON metadata omits payload. CLI preview symbol itself encodes the payload; do not share terminal matrix if information is private. Input ≤2048 UTF-8 bytes, capacity also depends on ECC, side ≤4096 pixels. Contact vCard 3.0 escapes/folds fields; scanners may interpret contacts differently. No requirement for Python or an external QR backend.

**Anyone who sees the QR image may decode it. QR codes are not encryption.** Only public information. Reject obvious Wi-Fi/OTP/private-key payloads, credential-bearing URLs and known credential-like query/fragment keys in URL mode. Heuristics are not a comprehensive secret detector. Do not enter passwords, access tokens, personal contacts or other nonpublic information. No successful camera decoding guarantee under all lighting, printing, size or scanning conditions.

Linux synthetic tests and actual CLI PNG export verified; independently decoded three generated PNGs (Cyrillic text, public URL and synthetic vCard) with existing libzbar, GUI compilation checked; Windows and interactive GUI unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](QRComposer-0.2.0-native-source.zip)

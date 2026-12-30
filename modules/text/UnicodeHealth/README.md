# UnicodeHealth
[Русский README](README.ru.md)
Native local educational Unicode inspection for selected UTF-8 file or text explicitly pasted into editor. Detect format/bidi/control characters, unusual whitespace, combining marks, variation selectors, private-use/unassigned codepoints and normalization status. Findings contain scalar line/column, byte offset and codepoint, no raw source text. Preview and explicitly save a new NFC/NFD/NFKC/NFKD file; source unchanged.

```sh
cargo run --release -- --gui
cargo run --release -- text.txt --json
cargo run --release -- text.txt --normalize nfc --output normalized.txt
cargo test --no-default-features --locked
```

Many flagged characters are legitimate; not a spoofing detector, malware scanner, language identifier or grapheme analysis. Compatibility normalization can change meaning; inspect preview. Reports may disclose flagged Unicode codepoints and positions; review before sharing. Explicit normalized output contains original visible text and may contain private information. UTF-8 only, max 4MiB input, normalized output 16MiB, first 10k findings (counts complete). New-only exports, no uploads/network. MIT.

# TextLens 0.2 (Rust)
[Русский](README.ru.md)

Local Unicode inspection with native egui GUI and CLI. Paste explicitly or choose UTF-8/UTF-16 (BOM-aware or LE/BE)/CP1251/Windows-1252 input. File/stdin strict ≤8 MiB, 2M code points. UTF-8 retains BOM code point; BOM-aware UTF-16 consumes it (requires BOM; choose LE/BE otherwise). Invalid encodings fail without echoing bytes.

```sh
cargo run --release -- gui
cargo run --no-default-features -- inspect --file document.txt
cargo run --no-default-features -- inspect --stdin --json
cargo run --no-default-features -- clean original.txt new.txt --normalize NFC --line-endings lf
cargo test --no-default-features
```

Control/format/bidi/zero-width marks, unusual spaces, variation selectors, invisible fillers, unassigned characters, line ending counts, code-point positions, script-letter counts and mixed-token evidence. NFC/NFKC comparison without automatic alteration. Rust uses Unicode category/script/name/normalization libraries: script properties can differ from original Python name heuristics, and versions of tables may differ. Rust strings cannot contain surrogate code points. Reports contain metadata only (no ordinary text, token strings or paths), 300 detailed findings and 100 mixed positions, full aggregate counts.

Desktop supports explicit metadata export, side-by-side cleanup preview and new UTF-8 save; file source is read-only and loaded file/preview display limited to 100k code points, full analysis/export. Cleanup options off by default. Meaningful joiners, bidi controls and NFKC transformations can alter content; review carefully. No general sanitization guarantee. No network, clipboard monitoring, automatic clipboard access, input mutation or overwrite. A failed write may leave a partial newly created output; no pathname deletion. Windows visuals/binaries not verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](TextLens-0.2.0-native-source.zip)

# DocDiff 0.2 (Rust)
[Русский](README.ru.md)

Compare two explicitly selected local text files. Native egui GUI with encoding pickers, ignore options, background comparison, aligned two-column virtualized line view, synchronized vertical scrolling, independent horizontal character offset controls, color line/character highlights, next/previous change navigation and metadata-only export. Content-bearing review patch requires a separate explicit confirmation.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- original.txt updated.txt
cargo run --no-default-features -- original.txt updated.txt --ignore-whitespace --ignore-line-endings
cargo run --no-default-features -- original.txt updated.txt --left-encoding cp1251 --right-encoding utf-8 --json --output audit.json
cargo run --no-default-features -- original.txt updated.txt --patch-output review.diff --include-content
cargo test --no-default-features
```

UTF-8, BOM-aware UTF-16 (BOM required for auto; choose explicit LE/BE otherwise), CP1251 and Windows-1252 strict decoding. 4 MiB/file, 2M code points, 20k CR/LF lines. Compare missing final newline separately; whitespace collapse and line-ending-type normalization optional. Bounded sparse candidate-pair LCS (Hunt–Szymanski) rather than Python SequenceMatcher; ambiguous alignments can differ. Preserve common prefix/suffix, coarse changed middle when >2M candidate pairs. Character pairing by order, detailed spans limited by line length and work budget, otherwise whole-line highlights. Up to 1000 detailed report ranges; totals cover comparison. Default report excludes names, paths, lines and character strings; encoding metadata and counts only.

Patch is explicit **content disclosure** (UTF-8 LF-normalized original lines, generic LEFT/RIGHT headers, ignores display options). Can include secrets; review before sharing. Not byte-preserving/apply-guaranteed. Line-ending-type-only changes may produce an empty patch. CLI exit 0 equal, 2 differences, 1 error. No uploads, telemetry, source modification, patch application or overwrite. Failed output may remain incomplete, never automatic deletion. Visual GUI/Windows builds unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](DocDiff-0.2.0-native-source.zip)

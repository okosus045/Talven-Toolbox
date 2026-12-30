# RegexPlaygroundSafe
[Русский README](README.ru.md)
Local bounded Rust regex playground, native GUI with editable sample, pattern and flags, highlighted nonoverlapping matches, capture spans, cancellation and new-only JSON report. CLI selected UTF-8 sample. Reports omit raw text and pattern.

```sh
cargo run --release -- --gui
cargo run --release -- sample.txt --pattern '(error|warning): (.+)' --ignore-case --json
cargo test --no-default-features --locked
```
Rust regex supports no lookaround/backreferences. 256KiB text, 4096-byte pattern, bounded compiled regex/DFA, 64 captures, 2000 matches; cooperative 2s budget between matches, not a hard real-time limit. Zero-width matches shown as spans. Byte offsets, 1-based line and scalar column; no grapheme analysis. GUI preview first 16k scalars. No upload/input changes. MIT.

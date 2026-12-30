# ReadabilityLens 0.2 (Rust)
[Русский](README.ru.md)

Local heuristic reading-length analysis, native egui GUI, CLI. UTF-8/BOM text or pasted text, up to 250,000 characters and 1 MB per file. Word/paragraph/sentence lengths, reading time, long sentences, repeated word phrases (top 20, up to 200 occurrences), optional approximate English Flesch. Unicode byte spans refer to original text. The desktop highlights local spans inline and shows colored excerpts in the review pane without changing text. Reports contain only aggregate numbers/heuristic notes, never words or paths. Explicit new-only JSON export. No network or clipboard monitoring.

```sh
cargo run --release -- gui
cargo run --no-default-features -- inspect --file sample.txt --wpm 200
cargo run --no-default-features -- inspect --stdin --english-flesch
cargo test --no-default-features
```

This is not a quality/intelligence score. Word and paragraph heuristics and lowercase normalization can differ from Python Unicode casefold at edge cases; mixed scripts and abbreviations can defeat sentence estimates. No medical/financial inference. Rust source; Windows binary and visual GUI verification separate.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ReadabilityLens-0.2.0-native-source.zip)

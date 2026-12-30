# SubtitleFix 0.2.0 (Rust)
Local timing inspector and uniform retiming utility for **your selected SRT and WebVTT subtitle files**. Native Rust eframe/egui GUI and CLI, no Python. No speech recognition, content generation, external search, network calls or automatic overwrites. Use only material you are entitled to edit.

```sh
cargo build --release --locked
cargo run --release -- gui
cargo run --release -- inspect my.srt
cargo run --release -- preview my.srt --shift-ms -250 --stretch 1.01
cargo run --release -- export my.srt corrected.srt --shift-ms -250 --stretch 1.01 --apply
cargo test --no-default-features --locked
```
Stable Rust. CLI-only `cargo build --release --locked --no-default-features`; binary `target/release/subtitlefix` (Windows .exe). Linux GUI requires X11/OpenGL and file dialog portal; no installer bundled.

- Parse SRT indexes and HH:MM:SS,mmm; WebVTT header, IDs, MM:SS.mmm / HH:MM:SS.mmm, cue settings and NOTE/STYLE/REGION blocks.
- Detect malformed timecodes, negatives, non-positive lengths, duplicate SRT indexes, order, overlap, empty text and excessive approximate reading speed. Error blocks are never silently dropped; fix malformed files manually. Sufficient positive shift can fix negative timestamps.
- Exact rational calculation `new_ms = round(old_ms × stretch + shift_ms)`, anchored at time zero with half-away-from-zero ties. Stretch 0.1–10, bounded decimal/exponent input (100 characters); shift ±24h. Recognized VTT inline timing tags retimed and checked for strict increase inside cue.
- Approximate reading speed strips tags, decodes entities and counts Unicode characters; overlap/reading speed advisory only.
- UTF-8/UTF-8 BOM/UTF-16 BOM input up to 16 MiB. Output UTF-8 canonical timing/line breaks; payload and recognized metadata preserved, except recognized inline timestamps. Not every arbitrary extension/player quirk validated.
- Native GUI opens explicit local subtitle, source/preview timing and issues only, change invalidates prior preview; explicit export only to new matching extension when no blocking issue. CLI export requires --apply after preview. No payload display, media analysis, individual cue editor or automatic guessed synchronization.

[Русский README](README.ru.md) · [MIT](LICENSE)

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](SubtitleFix-0.2.0-native-source.zip)

# KeyboardRescue 0.2 (Rust)
[Русский](README.ru.md)

Recover standard US QWERTY ↔ Russian ЙЦУКЕН mistyped text. 94 one-to-one physical key states including shifted punctuation, ё/Ё, letters and digits. Other characters, spaces, line breaks, emoji pass through. Punctuation changes intentionally; mixed layouts and nonstandard keyboards remain ambiguous.

Native egui GUI: type/paste using ordinary user editing, open UTF-8 explicitly, Preview both (Ctrl+Enter), review both panels, optionally Copy or Save one direction to a new file. No background clipboard monitoring, typing automation, keylogging or network. The optional uncertain hint uses small built-in vocabulary and never makes the decision. No history database.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- --text Ghbdtn --direction en-ru
cargo run --no-default-features -- --text Ghbdtn --json --suggest
cargo run --no-default-features -- --file input.txt --direction ru-en --output recovered.txt
cargo test --no-default-features
```

Also supports --stdin. A single direction without JSON/--output emits exact UTF-8 bytes without additional newline; UTF-8 BOM accepted, CRLF preserved in CLI. GUI/OS clipboard may normalize line endings. Input bytes ≤1 MiB or direct text ≤1 Mi characters. Input must be an ordinary local file; direct symbolic links/reparse points/UNC syntax rejected. No overwrite. Avoid CLI arguments for sensitive text if history is recorded. Rust/egui source; Windows binary and visual GUI test not included. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](KeyboardRescue-0.2.0-native-source.zip)

# LicenseNoticeAssembler
[Русский README](README.ru.md)
Combine only license/notice text snippets you explicitly provide. Native GUI add/reorder/remove snippets, edit labels/title, preview and save new notice. CLI accepts repeatable LABEL=PATH. Snippet content preserved as UTF-8 bytes (separator/newline added around it), original paths not included automatically.

```sh
cargo run --release -- --gui
cargo run --release -- --snippet "Library A=LICENSE-A.txt" --snippet "Library B=notice.txt" --output THIRD-PARTY-NOTICES.txt
cargo test --no-default-features --locked
```
Only an assembler, not license discovery, legal advice or compliance verification; user must provide correct complete text and inspect output. Up to 100 snippets, 512KiB each, 4MiB combined. Explicit labels in output, no network/auto scans or source modifications, exclusive new file (write failure may leave partial output). MIT.

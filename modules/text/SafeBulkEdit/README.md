# SafeBulkEdit 0.2.0 — Rust native port
[Русский](README.ru.md)

Preview-first literal replacement in explicitly selected local UTF-8 files. Never modifies originals, no recursion, regex, network, or execution.
```sh
cargo run
cargo run --no-default-features -- preview one.txt two.txt --find old --replace new
cargo run --no-default-features -- preview one.txt --find old --replace new --diff 1
cargo run --no-default-features -- export one.txt --find old --replace new --directory ./empty-folder --confirm-export
cargo test --no-default-features
```
Rust stable/Cargo; native egui GUI with system file chooser by default; CLI-only optional build. Dependencies downloaded at build time, offline runtime. GUI select files, enter literal find/replace, preview, optional local diff, explicitly confirm and choose empty destination. Background operation with cancellation checked between files. CLI requires explicit export flag and recomputes preview. No overwrite; unchanged files are copied too.
Default counts report contains only numeric file IDs, matches, sizes, UTF-8 BOM flags. Diff opt-in (64 KiB, 1000 lines, 20k chars) displays line endings. Confidential literals in CLI arguments may be visible to shell/history. Strict UTF-8, BOM and untouched bytes/newline preserved. Exact case-sensitive nonoverlapping replacement; empty find invalid, empty replacement permitted. Basename casefold/NFC collisions and duplicate source identity rejected, Windows unsafe names and symlinks/reparse paths refused. 4 MiB each, 32 MiB batch, 128 files, 65,536-character literals.
Sources fingerprinted/rechecked before export. Unix pinned output directory fd with exclusive openat; Windows file identity checks and exclusive creation, no guarantee against malicious concurrent path relocation. No cleanup deletion even on failure; partial new files may remain. Review and use a fresh empty folder. No atomic batch promise. Files fsynced. Windows/macOS and actual GUI appearance require separate validation. MIT.

Verified Linux: 21/21 synthetic core and CLI integration tests passed with `cargo test --no-default-features --locked`.

Default GUI feature also passed Linux `cargo check`; actual window rendering/interaction not tested in a live desktop session.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](SafeBulkEdit-0.2.0-native-source.zip)

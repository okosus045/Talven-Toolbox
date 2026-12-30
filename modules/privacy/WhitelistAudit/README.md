# WhitelistAudit
[Русский](README.ru.md)
Native Rust/egui explicit manual allowlist versus input list. Whole-line literal exact default, optional glob * (zero or more chars), ? (one Unicode scalar), case-insensitive optional. No regex execution supplied by user, no device scan or access enforcement. Result line numbers and matching pattern line numbers only. 128 KiB allowlist/256 patterns/512 bytes, 2 MiB input/10k rows/1024 bytes. New-only report.

    cargo run --locked -- allow.txt input.txt --glob
    cargo run --locked --features gui -- --gui

Exit 0 all listed, 1 not matched, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

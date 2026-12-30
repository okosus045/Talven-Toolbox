# BackupFreshnessAudit
[Русский](README.ru.md)
Native Rust/egui checks declared backup age against a user-supplied date and per-item retention policy. JSON manifest example: [{"label":"Work","last_success":"2024-02-29","max_age_days":7}]. Null means unknown; future dates flagged; exact threshold fresh. Only selected manifest read (1 MiB, 10k rows), not backups; no guarantee of backup integrity/restore. Labels hidden by default. New-only report.

    cargo run --locked -- manifest.json --as-of 2024-03-01
    cargo run --locked --features gui -- --gui

Exit 0 all fresh, 1 needs review, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

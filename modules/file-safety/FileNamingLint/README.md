# FileNamingLint
[Русский](README.ru.md)
Native Rust/egui naming convention linter for explicit UTF-8 name/path list (one per line). Snake/kebab/Pascal ASCII basename patterns, lowercase alphanumeric extension, maximum basename characters, basic nonportable components, repeated case-insensitive paths. Names hidden by default. No actual file access except list, no renames. 2 MiB/20k lines. This is a naming policy, not exhaustive cross-platform path validation.

    cargo run --locked -- names.txt --style kebab --include-names
    cargo run --locked --features gui -- --gui

Exit 0 no violations, 1 flagged, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

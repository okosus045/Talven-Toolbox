# ReportMergeDesk
[Русский](README.ru.md)
Native Rust/egui top-level JSON object merge: selected 2–16 local reports, distinct keys combined, structurally identical duplicates deduped, conflicting keys never overwritten. Preview conflict source indices; key names opt-in, values never in preview. Explicit new-only merge export; conflicts require explicit --omit-conflicts (all conflicting keys omitted). Merged output contains values from sources: review privacy before sharing. Top-level duplicate keys rejected; nested duplicate keys use parser semantics. Not schema validation. 1 MiB per file, 10k keys/report, aggregate 40k keys, parser depth limit.

    cargo run --locked -- first.json second.json --include-keys
    cargo run --locked -- first.json second.json --output merged.json --confirm-merge --omit-conflicts
    cargo run --locked --features gui -- --gui

Exit 0 no conflicts, 1 conflicts, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

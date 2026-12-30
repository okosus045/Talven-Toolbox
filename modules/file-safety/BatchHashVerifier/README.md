# BatchHashVerifier
[Русский](README.ru.md)
Native Rust/egui offline SHA-256 verifier for explicitly chosen root plus GNU SHA256SUMS UTF-8 manifest. Reads only listed files, no recursion/discovery. Reports match/mismatch/unavailable; names hidden by default. Local regular single-link files, guard ancestors, reject traversal/absolute/ADS/reserved paths and case duplicates. 1 MiB manifest, 1000 entries, 1 GiB/file, 4 GiB aggregate budget; changed files unavailable. GUI progress/cancel. No upload or original changes; report new-only. A match does not prove publisher or malware safety.

    cargo run --locked -- ./selected-folder SHA256SUMS.txt
    cargo run --locked -- ./selected-folder SHA256SUMS.txt --include-names --report results.json
    cargo run --locked --features gui -- --gui

Exit 0 all matched, 1 mismatch only, 2 error/unavailable. Tests cargo test --locked --all-features. MIT. Native GUI compile/link only; visible Windows rendering untested.

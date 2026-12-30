# ArchiveSafetyCheck
[Русский](README.ru.md)
Native Rust/egui static ZIP central-directory inspection, no extraction or payload reads. Reports declared sizes, traversal/absolute names, Windows reserved names, case collisions, symlink attributes, encryption, executable extension, extreme declared ratio, unsupported compression. Metadata may lie: no CRC/payload/local-header verification, no malware guarantee. Names hidden by default. Local regular single-link file only; ZIP32 up to 4 GiB-1, central directory 16 MiB/25k entries, ZIP64/multipart refused. New-only report.

    cargo run --locked -- archive.zip --include-names --report report.json
    cargo run --locked --features gui -- --gui

Exit 0 no metadata warnings, 1 flags, 2 error. Tests cargo test --locked --all-features. MIT. GUI builds, visible window/Windows runtime untested.

# FolderRecipes 0.2.0
Native Rust preview-only folder organization recipes. No Python, move/copy/rename/delete/apply action, content reading, network or tracking.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- --gui
    cargo run -- ./folder --recipe type
    cargo run -- ./folder --recipe date --recursive
    cargo run -- ./folder --recipe extension --json
    cargo run -- ./folder --rules recipe.txt --output plan.json
    cargo test --all-features --locked

Run folderrecipes.exe --gui after Windows release build. Native egui accepts explicit folder, editable prioritized rules and type/date/extension presets, recursive source toggle, background preview/cancel, searchable/status-filtered results and explicit new-only JSON export. GUI displays first 500 matching proposals; CLI text first 1000, JSON includes all observed rows subject to output cap.

Rules are UTF-8 lines kind | pattern | relative destination. Blank/comment lines ignored; first match wins, up to 50. Example:

    extension|.pdf,.docx,.txt|Documents
    date|2025|Archive/{year}/{month}
    glob|Screenshots/*|Images
    glob|*|{category}

Extension matches last case-insensitive suffix, comma-separated list or none. Date matches UTF-8 UTC modification YYYY, YYYY-MM or YYYY-MM-DD, not EXIF or creation date. Glob case-folded relative path with forward slashes; star may span separators. No absolute/traversal patterns. Templates only {year}, {month}, {extension}, {category}; portable relative folders, filename unchanged. Built-ins type categories, By date/year/month, By extension/suffix.

Existing destinations, parent non-directory/link, portable parent/name collision, duplicate proposed destinations, planned file-as-parent and planned parent spelling collisions are conflicts. Existing occupied remains blocked even if occupying file also has a proposal. Exact already-in-place is separate. All observed descendants used for occupancy even without recursive source proposals; incomplete inventory turns otherwise plausible proposals unknown. Links/reparse points, special files, separate Unix filesystems and non-Unicode/unavailable entries not traversed. Windows UNC refused.

Bounds: 50,000 entries, depth 32, 50 rules, 64 KiB local rule file, 64 MiB streamed JSON. Issue detail capped at 1000 with total count. No absolute root or file content exported; relative paths and custom rules can reveal personal information and grouping by date reveals modification dates. Review exports. New report only; failed writes can leave a newly-created partial file, never auto-deleted. Stable local folder required: not an atomic snapshot, reservation or hardened filesystem sandbox.

CLI: 0 complete/no observed conflicts, 2 conflicts or incomplete, 1 invalid input/error. MIT.

Save reports outside the inspected folder when possible; creating a report inside it changes the next inventory.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FolderRecipes-0.2.0-native-source.zip)

# FontScope 0.2.0
Native Rust desktop and CLI for local SFNT metadata, sample Unicode cmap coverage and byte-identical duplicate candidates (matching SHA-256). No font installation, rendering, execution, outline export, decompression of web fonts, network or original modifications.
[Русский README](README.ru.md)

    cargo run --release -- --gui
    cargo run --release -- "./MyFonts" --sample "Hello Мир 😀"
    cargo run --release -- Example.ttf --sample-file sample.txt --json
    cargo run --release -- ./MyFonts --json --output report.json
    cargo test --no-default-features

Select files/folders, enter or load a UTF-8 sample, inspect, review each face or duplicate groups, cancel between inventory work, and optionally export a new JSON file. Native variable-axis (fvar) metadata always enabled; --fonttools is accepted for command compatibility but does not invoke Python. Reports contain local paths, selected metadata names, sample codepoints and SHA-256, explicitly private: review before sharing. New-only output; a failed write may leave a partial new file.

TrueType/OpenType and TTC/OTC collections, name/style/version/PostScript, glyph counts, variable axes. Bounded Unicode cmap formats 0/4/6/10/12/13; combined Unicode subtables, zero and out-of-range glyphs excluded. Unsupported/malformed subtables cause unknown coverage rather than unsupported absence. WOFF/WOFF2 hash only. Controls, formatting scalars, and variation selectors excluded. Mapping is not rendering or shaping; ligatures, fallback, combining sequences and glyph outlines are not evaluated. No complete hostile-font validator.

Bounds: 64 MiB per font, 16 MiB per metadata table, 64 collection faces, 256 tables, 128 cmap subtables, bounded segments/groups and metadata work, sample ≤4096 scalars, 30,000 directory entries, 1 GiB cumulative read and 32 MiB compact per-file report payload. Skips symlink/reparse entries, special directories and remote UNC paths. Not a filesystem sandbox or race-proof guarantee; choose trusted local folders. No private directory discovery outside explicit selection. Linux synthetic metadata fixtures and actual CLI tested; GUI compile checked, Windows and visual GUI unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FontScope-0.2.0-native-source.zip)

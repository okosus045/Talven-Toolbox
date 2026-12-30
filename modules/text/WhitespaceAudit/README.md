# WhitespaceAudit
[Русский](README.ru.md)
Native Rust/egui local UTF-8 whitespace audit: CRLF/LF/lone CR counts, tabs, trailing ASCII spaces/tabs, final newline. Optional LF/CRLF normalization, stripping, fixed spaces per tab (not tab-stop expansion); preserve presence/absence of final newline. Explicit new-only export, original untouched. Whitespace can affect code, Markdown and data; review before sharing. No raw text in summary. Input 4 MiB, output 32 MiB.

    cargo run --locked -- file.txt
    cargo run --locked -- file.txt --endings lf --strip-trailing --output copy.txt --confirm-normalize
    cargo run --locked --features gui -- --gui

Tests cargo test --locked --all-features. MIT. GUI builds, visible Windows rendering untested.

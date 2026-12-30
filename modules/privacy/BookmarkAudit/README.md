# BookmarkAudit 0.2 (Rust)
[Русский](README.ru.md)

Local Netscape bookmark HTML export audit. Native egui GUI with explicit file picker, worker/cancel, aggregate counts and hints, explicit local reveal of private rows, aggregate-only JSON export.

    cargo run --release -- gui
    cargo run --release -- gui --lang ru
    cargo run --no-default-features -- audit examples/sample.html
    cargo run --no-default-features -- audit examples/sample.html --export report.json
    cargo run --no-default-features -- audit examples/sample.html --reveal
    cargo test --no-default-features

Export bookmarks yourself; requires Netscape declaration and UTF-8/BOM. No installed browser profiles, history, cookies or passwords read. HTML is parsed, not rendered; HTML entities decoded, script/style/iframe/object/template ignored. Folder hierarchy/heading/title counts and duplicates. Bounded 4 MiB, 5000 bookmarks/folders, 64 directory/ignored depth, 4096 characters/href, 300/title. Malformed/oversized rows, limits/cancelled status explicit. Approximate bounded HTML tokenizer rather than full browser HTML parser.

Cautious HTTP(S) normalization: lower scheme/ASCII host, remove default ports, absent path becomes /; retain raw path case/dots/escapes/query order/fragment and empty delimiters. Userinfo and Unicode hostname URLs stay exact; malformed/unusual authority excluded. Non-HTTP(S) excluded. Plaintext HTTP, userinfo, punycode, non-ASCII, malformed/relative/special schemes and whitespace/control hints are **not phishing/reputation/safety verdicts**. No DNS/HTTP/URL opens.

Aggregate reports contain no URLs, titles, folder names, hash or selected path. --reveal or GUI checkbox explicitly reveals rows locally (URLs may include credentials/query values). All exports remain aggregate-only; counts can still reveal broad usage patterns. Direct links/reparse/UNC refused, Unix hardlinks skipped; stable descriptor metadata checks not a sandbox against adversarial parent replacement. New-only report, no original rewrite/overwrite/browser changes. CLI exit 0 complete, 1 partial/cancelled, 2 invalid/read/write. No automatic upload. Windows/visual GUI verification separate. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](BookmarkAudit-0.2.0-native-source.zip)

# FileSplitProof 0.2.0
Native Rust migration of local streamed splitting and verified rejoining. No Python, network, execution, upload or input deletion.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- gui
    cargo run -- split large.bin new-parts --part-bytes 104857600
    cargo run -- rejoin new-parts/manifest.json new-parts rebuilt.bin
    cargo test --all-features --locked

Run filesplitproof.exe gui after Windows release build. In egui choose Split/Rejoin and enter explicit source/manifest, parts directory and part bytes/new output fields. Worker gives byte progress and cancellation. Normal close waits for cancellation cleanup; forced process termination may leave partial files.

New directory/output required, no overwrite. Canonical part-000001.bin names; manifest includes exact part sizes, part and whole SHA-256, never original name/path. Empty files have one empty part. Maximum 64 GiB and 512 parts; 1 MiB streaming blocks. Schema 1 compatible with original Python manifests; unknown, duplicate, malformed fields, unsafe names, missing parts, incorrect lengths/part hashes/whole hash rejected. Extra files ignored. Manifest only controls canonical names inside explicitly chosen parts directory. Links/reparse points and Windows UNC paths refused; ordinary ancestors and file identity/metadata checked. Use stable trusted folders, not adversarial concurrent file replacement.

Hashes cover bytes read/written, not a separate disk readback. A matching manifest cannot prove authenticity or safety. On error/cancel, best-effort cleanup only for outputs still matching retained handles, with no deletion of uncertain paths. Split intentionally leaves the exclusively created directory. Windows may retain files if OS prohibits removing open handles; inspect uncertain outputs manually. No input deletion or overwrite. CLI: 0 success, 2 error.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FileSplitProof-0.2.0-native-source.zip)

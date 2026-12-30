# DownloadProof 0.2.0
Native Rust migration of local streaming SHA-256/SHA-512 verification, with optional egui desktop and headless CLI. No Python, network, extraction, execution, deletion or input mutation.

[Русский README](README.ru.md)

    cargo build --release --features gui
    cargo run --features gui -- --gui
    cargo run -- file.zip --checksum YOUR_HEX_DIGEST
    cargo run -- file.zip --checksum YOUR_HEX_DIGEST --expected-bytes 123456
    cargo run -- file.zip another.zip --manifest SHA256SUMS.txt --algorithm sha256 --report report.json
    cargo test --all-features

In the desktop UI, enter explicit local file paths (one per line) and either digest or manifest path, optionally expected bytes with pasted digest. Verification runs in a worker, with progress and cancellation. Export a report to a new path only. Names hidden unless explicitly enabled.

Manifest parsing supports UTF-8 GNU sha256sum/sha512sum and BSD SHA256(name) = digest / SHA512(name) = digest. Manifest filenames are never opened; only the selected files are verified. Exact basename matching, Unicode casefold ambiguity refusal and explicit algorithm for mixed candidates. Limits: 4 MiB manifest/20k entries, 64 GiB selected file. Symbolic links and reparse points rejected; Windows UNC paths refused. File metadata and descriptor checked before/after; not a sandbox against concurrent hostile path replacement.

Statuses: match, checksum/size mismatch, shorter than trusted expected size, missing/ambiguous manifest entry. A checksum match does not prove authenticity or safety. Without trusted expected size, truncation cannot be concluded. Reports include hashes/status/counts but no paths/basenames by default; hashes can identify known files. --include-names explicit opt-in. Reports never overwrite. CLI: 0 all match, 1 mismatch/unknown, 2 error.
MIT.

After release build, run target/release/downloadproof --gui (Windows: downloadproof.exe --gui).

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](DownloadProof-0.2.0-native-source.zip)

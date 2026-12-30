# ConfigDiff 0.2 (Rust)
[Русский](README.ru.md)

Local structural JSON/TOML/INI comparison. Native egui GUI, CLI. Choose before/after, automatic or explicit formats, filtered redacted changes, background comparison cancellation between nodes, paths-only mode, new-only JSON report. No input edit, interpolation, external references or network.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- before.json after.json --json
cargo run --no-default-features -- before.toml after.toml
cargo run --no-default-features -- before.ini after.ini --paths-only --json
cargo run --no-default-features -- before.cfg after.cfg --old-format ini --new-format ini
cargo test --no-default-features
```

Strict JSON grammar and duplicate decoded keys, arbitrary-precision integers and type-sensitive floating values. Rust scalar strings reject unpaired surrogate escapes; number token bound 4096. TOML via local toml parser, typed dates/times, NaN equality. INI strict sections/options, case-preserving, literal strings, ordinary [DEFAULT], continuation lines; some edge syntax differs from Python ConfigParser (e.g. trailing section text). No evaluation. Formatting/comments/object order excluded. Arrays by index. Added/removed nonempty containers expand to leaf paths; secret-like subtrees collapse to one masked change. Repeated exact secret string values and common credential-looking values masked. JSON Pointer-style escaped paths, control/clipped display. Report counts include omitted rows unless cancelled. GUI shows first 10k filtered rows; report includes selected cap (1–100k).

Heuristic masking is **not guaranteed anonymity**. Paths and arbitrary names/values may expose sensitive information; choose paths-only and review before sharing. No secret hashes or reveal mode. Reports exclude original file paths and raw config; parse errors generic. 1 MiB UTF-8/BOM files, 64 levels, 50k nodes, 1024-character keys, direct symlinks/reparse/UNC/special files rejected. No application-validity/operational safety guarantee. New-only output, incomplete new file may remain after write failure rather than deleting path. Windows binary/visual GUI verification separate. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ConfigDiff-0.2.0-native-source.zip)

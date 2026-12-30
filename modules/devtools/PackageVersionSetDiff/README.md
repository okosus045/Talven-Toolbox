# PackageVersionSetDiff
[Русский README](README.ru.md)
Compare manually supplied package=SemVer lists. Native editors/CLI, added/removed, upgraded/downgraded, build-metadata-only, unchanged counts. Optional named details, new JSON only. No package install, registry lookup, dependency solver or compatibility/security claims.
```sh
cargo run --release -- --gui
cargo run --release -- old.txt new.txt --include-details --json
cargo test --no-default-features --locked
```
One exact case-sensitive name=version per line, comments #, duplicate names rejected. SemVer precedence ignores build metadata (separate category). 2MiB/20k lines each, names/versions ≤256 bytes. Default no identifiers in report. MIT.

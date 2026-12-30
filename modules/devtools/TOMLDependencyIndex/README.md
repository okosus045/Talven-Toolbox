# TOMLDependencyIndex
[Русский README](README.ru.md)
Local lexical Cargo.toml dependency declarations: name, optional package rename, normalized SemVer requirement, source kind registry/git/path/workspace/mixed, scope and feature count. Native GUI filter/CLI/new JSON. Git URLs, registry/path values, target expressions and invalid version strings omitted. No Cargo execution, resolution or external fetch.
```sh
cargo run --release -- --gui
cargo run --release -- Cargo.toml --json
cargo test --no-default-features --locked
```
Root/build/dev, workspace and target groups indexed separately (target conditions not evaluated, names anonymized to group index). Version parsed with Rust semver, invalid version flagged; no resolved installed versions, lockfile/vulnerability or compliance analysis. 2MiB UTF-8 TOML/10k entries, duplicate keys rejected. Names can reveal information. MIT.

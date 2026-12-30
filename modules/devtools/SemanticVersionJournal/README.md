# SemanticVersionJournal
[Русский README](README.ru.md)
Manual release journal: enter current stable SemVer, categorize changes, inspect highest proposed bump and Markdown release notes. Native editor and CLI, new-only notes. No project scanning, network, version changes or publication.

```sh
cargo run --release -- --gui
cargo run --release -- 1.2.3 --change 'fix=Correct bug' --change 'feature=Add export' --output release.md
cargo test --no-default-features --locked
```
Manual rule breaking→major (including 0.x), feature→minor, fix→patch, docs/other→none. No automatic compatibility analysis; no prerelease/build inputs. Up to 1000 one-line changes of 4096 bytes. Explicit notes contain your descriptions; stdout JSON only proposal. MIT.

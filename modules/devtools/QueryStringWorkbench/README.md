# QueryStringWorkbench
[Русский README](README.ru.md)
Offline UTF-8 query string editor. Decode ordered pairs, preserve duplicate keys and distinction between flag and empty value, edit/reorder/add/remove, choose URI vs form + mode, encode, explicitly copy or save new text. CLI accepts query or explicit local file, stats only by default; opt into pair values. No full URL parsing or network.

```sh
cargo run --release -- --gui
cargo run --release -- 'a=1&a=2&flag' --json
cargo run --release -- --file local-query.txt --form --output normalized.txt
cargo test --no-default-features --locked
```
Strict percent escapes and decoded UTF-8; # rejected, raw query only (optional leading ?). Canonical encoding uses uppercase hex, unreserved ASCII; form mode spaces become +. Query/values can contain credentials and shell history may retain args; use GUI for sensitive samples. 256KiB decoded input, 2000 pairs, 768KiB encoded; no overwrite. MIT.

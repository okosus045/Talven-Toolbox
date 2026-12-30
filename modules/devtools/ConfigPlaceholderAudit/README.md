# ConfigPlaceholderAudit
[Русский README](README.ru.md)
Local lexical template audit: compare literal single-line ${NAME} and {{NAME}} references with explicitly supplied key names, find missing, unused, repeated tokens and malformed lines. Native GUI, CLI, exclusive JSON output. Key list accepts one ASCII identifier per line, not KEY=value; never reads environment or resolves secrets.

```sh
cargo run --release -- --gui
cargo run --release -- config.template keys.txt --json
cargo test --no-default-features --locked
```
No interpolation, escaped syntax, conditional/default expression or template-engine evaluation; comments scanned. 4MiB/100k template lines, 50k occurrences, key list 1MiB/20k lines. Reports names/counters only, no raw template values; names may be sensitive. No network or original changes. MIT.

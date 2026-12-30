# Verification
- Stable Rust/Linux x86_64, bundled IANA 2025b from chrono-tz 0.10.4.
- 34/34 integration tests pass: five-field syntax, Vixie day semantics, local/explicit start, fold/gap, nonhour transitions, historical second offsets, skipped whole day, leap-century gap, bounds/cancel, 12 deterministic UTC-minute differential reference cases, new-only export and real CLI.
- 14/14 complete JSON/exit plus 14/14 English/Russian text differential cases matched original Python CLI, including DST and historical offsets.
- Default eframe GUI `cargo check --locked` and `cargo build --locked` pass. Linked CLI returned both distinct New York 01:30 folds on 2024-11-03 in UTC order.
- Actual GUI entrypoint exits cleanly code 2 because no DISPLAY/Wayland in cloud. No visual or Windows runtime verification. No jobs scheduled/executed; original Python remains unchanged.

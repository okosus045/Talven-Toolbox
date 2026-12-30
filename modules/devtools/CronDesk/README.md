# CronDesk 0.2.0 (Rust)
Native Rust eframe/egui desktop and CLI for understanding a five-field cron expression and computing next matching **local wall-minute** instants. No scheduling, daemon access, task creation, execution, timers or service configuration, no Python. IANA data bundled from locked chrono-tz 0.10.4 (2025b), no runtime downloads; timezone rules may change.

```sh
cargo build --release --locked
cargo run --release -- gui --lang ru
cargo run --release -- explain '*/15 8-18 * * MON-FRI'
cargo run --release -- next '0 9 * * MON-FRI' --tz Europe/Berlin --start 2026-01-05T00:00:00+01:00 --count 10 --json
cargo run --release -- next '30 1 * * *' --tz America/New_York --start 2024-11-03T00:00:00-04:00 --count 3
cargo test --no-default-features --locked
```
Stable Rust. CLI-only `cargo build --release --locked --no-default-features`; binary `target/release/crondesk` (Windows .exe). Linux GUI needs X11/OpenGL and desktop file dialog portal. No prebuilt installer.

## Defined dialect
Five fields minute 0–59, hour 0–23, DOM 1–31, month 1–12/JAN–DEC, DOW 0–7/SUN–SAT. Accept values, lists, ascending ranges, wildcard, wildcard/range steps; 0 and 7 normalize to Sunday. No trailing commands, seconds, macros, descending ranges or wildcard combined with lists. Steps require wildcard/range and must be positive, no larger than field width.

Vixie-style syntactic rule: if either DOM or DOW starts with *, including */step, use AND. Otherwise use OR even if explicit numeric range contains all values. Month must always match.

## Timezones and safety
Explicit IANA zone/start: ISO YYYY-MM-DDTHH:MM[:SS[.fraction]][offset]. T or space, Z or numeric offset supported. No offset means local wall time: choose fold 0 (earlier) or 1 (later) if repeated; gap rejected. Explicit offset already determines instant, omit fold. Search strictly after start unless --inclusive; horizon 1–3660 elapsed days, count 1–1000. UTC ordering via bounded heap; nonexistent wall minutes skipped and both distinct repeated instants included. Historical second offsets and non-hour DST supported. Counters describe checked dates, not the whole horizon. Real cron daemon DST behavior may differ. No actual process execution guaranteed.

Native English/Russian desktop: explanation, timezone/ISO settings, fold/inclusive controls, bounded background calculation and cancellation, local/UTC/fold table, report copy or new JSON export. CLI --output creates a new file only. Exit 0 requested count found, 1 fewer in horizon, 2 error, 130 interrupted. Report contains explicitly supplied expression/zone/start; review before sharing. No internet, personal calendar/job inspection, scheduling writes or telemetry.

[Русский README](README.ru.md) · [MIT](LICENSE)

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](CronDesk-0.2.0-native-source.zip)

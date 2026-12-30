# TimeZoneDesk 0.2.0 (Rust)
Offline timezone conversion and working-hours overlap for planning. Native Rust eframe/egui GUI and CLI, no Python. Embedded IANA timezone data from locked chrono-tz 0.10.4 (2025b); no runtime downloads. Future timezone rules can change. Does not check people's availability, schedule meetings, or access calendars.

```sh
cargo build --release --locked
cargo run --release -- gui
cargo run --release -- zones
cargo run --release -- convert --source Europe/London --date 2026-11-05 --time 10:00 --zone America/New_York --zone Asia/Tokyo
cargo run --release -- overlap --source Europe/London --date 2026-11-05 --work Europe/London=09:00-17:00 --work America/New_York=09:00-17:00 --weekdays-only --minimum-minutes 30 --output meeting-options.txt
cargo test --no-default-features --locked
```
Stable Rust, CLI-only build `cargo build --release --locked --no-default-features`. Binary `target/release/timezonedesk` (Windows .exe). Linux GUI requires X11/OpenGL and desktop file dialog portal; no installer bundled.

- Explicit IANA zones, date 1900–2100, wall time HH:MM; conversion to UTC and local ISO instants, including second-based historical offsets.
- A repeated wall time returns both choices unless you explicitly choose earlier/later. A skipped time has no valid instant. CLI `--choice earlier|later`.
- Source local day defines a UTC search window (can be 23/25 hours). One rule per zone up to 30. Overnight shifts supported; weekdays-only applies to shift start date. Equal start/end rejected.
- Ambiguous/nonexistent work boundaries omitted and flagged incomplete, not guessed; uncertain source day boundary makes whole search unavailable. Valid intervals intersected in UTC, then projected into local zones. Real elapsed minutes, not wall-clock difference.
- Native GUI paste zone/rule list, explicit calculate, choice and local result; copy/export a new text report. CLI exit 0 resolved/complete, 1 ambiguity/nonexistence/incomplete coverage, 2 invalid input/export failure. Existing output never overwritten.
- No leap seconds, split shifts/holidays, network, accounts, calendar entries, actual participant free/busy or invitations. Review local report before sharing. Different IANA data versions may produce different results.

[Русский README](README.ru.md) · [MIT](LICENSE)

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](TimeZoneDesk-0.2.0-native-source.zip)

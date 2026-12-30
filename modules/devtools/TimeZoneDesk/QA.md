# Verification
- Stable Rust/Linux x86_64, bundled IANA 2025b from chrono-tz 0.10.4.
- 23/23 integration tests pass: UTC, fractional/historical offsets, date rollover, DST folds/gaps, explicit choice, overnight shifts and weekday start policy, incomplete boundaries, skipped entire day, 23-hour source day, interval merging/intersection, input limits, exclusive export and actual CLI.
- 25/25 actual Rust/Python CLI text/exit differential cases matched for tested common/historical zones, including Apia, Lord Howe and New York transitions. Different timezone database versions may differ.
- Default eframe GUI `cargo check --locked` and `cargo build --locked` pass. Linked CLI converts 12:00 UTC to 17:45 Kathmandu.
- GUI entrypoint launched and exits cleanly code 2 because no graphical DISPLAY/Wayland in cloud. No visual or Windows runtime verification. Original Python remains unchanged.

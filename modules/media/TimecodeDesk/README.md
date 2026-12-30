# TimecodeDesk (Rust)
Exact frame/timecode arithmetic. Native eframe/egui desktop and Rust CLI; no Python, audio/video generation, playback, file inspection or network.

Build with a current stable Rust toolchain:
```sh
cargo build --release
cargo run --release
cargo run --release -- parse '00:01:00;02' --rate 29.97 --drop
cargo run --release -- format 17982 --rate 29.97 --drop
cargo run --release -- seconds 1001/30000 --rate 29.97 --drop
cargo run --release -- offset '00:00:59;29' 1 --rate 29.97 --drop
cargo run --release -- duration '00:00:00:00' '00:00:10:00' --rate 24
cargo test --no-default-features
```
For a CLI-only build without GUI dependencies: `cargo build --release --no-default-features`. The executable is `target/release/timecodedesk` (Windows: `.exe`). Building the GUI on Linux requires standard X11/OpenGL development and runtime support; Windows uses native windows. No prebuilt installer included.

Supported rates: 23.976 = 24000/1001, 24, 25, 29.97 = 30000/1001, 30, 50, 59.94 = 60000/1001, 60. Fractional rates use exact rationals. Drop-frame mode uses a semicolon and only supports 29.97 (2 labels skipped per minute except multiples of 10) and 59.94 (4 skipped; full nominal frame labels, no field encoding). Skipped labels rejected; real frames never dropped. This is label arithmetic, not SMPTE metadata/transport/field coding.

Frame zero is 00:00:00:00 (NDF) or 00:00:00;00 (DF). Hours are elapsed and do not wrap at 24. Frames limited to 0..10^12. Seconds may be exact rational or decimal (80 ASCII characters max); nonintegral frame conversion requires floor/ceil/nearest rounding (nearest ties upward); default exact rejects fractional frames. Frame offsets may be negative but result cannot be negative. Durations end-exclusive by default; optional inclusive both endpoints. Exact seconds are fractions; the 9-place decimal rounds half-even for convenience. At fractional non-drop rates labels drift from wall-clock; drop labels approximate clock time but not exactly. No timezone or time-of-day interpretation.

[Русский README](README.ru.md) · [MIT](LICENSE)

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](TimecodeDesk-0.2.0-native-source.zip)

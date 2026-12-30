# AudioLevel 0.2.0
[Русский](README.ru.md)
Native Rust streaming local PCM RIFF/WAVE analysis. Reports exact integer rail counts, sample peak and RMS dBFS by channel/overall, up to 120 aggregate bins, and incomplete input coverage. 8/16/24/32-bit PCM tag 1 only (not float or extensible); 1–8 channels, ≤384kHz, ≤4h, 512MiB. No playback, recording, waveform or raw-sample export, no network. Digital rails are not proof of distortion, sample peak is not true peak.
- GUI: `cargo run --release -- gui`
- CLI: `cargo run --no-default-features -- inspect path.wav --output new.json`
- Tests: `cargo test --locked`
New-only JSON, no filenames or source paths in report. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](AudioLevel-0.2.0-native-source.zip)

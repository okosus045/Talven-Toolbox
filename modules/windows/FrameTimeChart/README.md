# FrameTimeChart 0.2 (Rust)
[Русский](README.ru.md)

Native egui GUI and CLI for selected local frame-time CSV logs. Explicit frame and optional numeric timestamp columns (1-based), duration/timestamp ms/us/s, spike threshold. Single report or two-log descriptive comparison, redacted new-only JSON export. Coarse per-run normalized min/max timeline or fixed histogram. Workers can cancel between CSV records and sample rows.

```sh
cargo run --release -- gui
cargo run --no-default-features -- list run.csv
cargo run --no-default-features -- analyze run.csv --frame 5 --time 2 --unit ms --time-unit s --spike 50
cargo run --no-default-features -- compare before.csv after.csv --frame 5 --time 2 --other-frame 4 --other-time 2 --export summary.json
cargo test --no-default-features
```

CSV comma/semicolon/tab, UTF-8/BOM, UTF-16 BOM, CP1252 fallback, decimal comma/point, scientific notation. Parser behavior in edge cases (blank records, malformed CSV) may differ from Python. 32 MiB/300k rows/256 columns/5M cells. Invalid/nonpositive durations or >100,000 ms excluded. Invalid timestamps omitted from plot, time reversal rejected. P50/P95/P99 nearest rank. Throughput FPS = 1000/mean ms; 1%-low estimate = 1000/mean slowest ceil(1%). Spikes >= threshold. Select actual inter-frame duration rather than FPS, GPU time or display latency. Logs with multiple streams should be filtered beforehand. No capture, game launch, injection, network or graphics stress. Comparison does not establish cause. Real Windows logs and GUI visuals not verified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FrameTimeChart-0.2.0-native-source.zip)

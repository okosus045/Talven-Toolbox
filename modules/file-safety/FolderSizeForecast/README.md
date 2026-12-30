# FolderSizeForecast
[Русский](README.ru.md)
Native Rust/egui scenario planner, no filesystem access. Enter total/free capacity, reserve, daily growth, weekly reclaim. Compare days until reserve breach/full, remaining and deficit; graph per scenario. All units MiB; reclaim happens after growth each seventh day, capped by modeled used space. Daily snapshots may miss intraday peaks. No guarantee; user estimates only. Up to 20 scenarios/3650 days, bounded integer arithmetic.

    cargo run --locked -- --capacity-mib 262144 --free-mib 40960 --reserve-mib 20480 --days 90 --scenario normal:512:1024
    cargo run --locked --features gui -- --gui

Tests: cargo test --locked --all-features. MIT. GUI compile/link only; visible Windows rendering untested.

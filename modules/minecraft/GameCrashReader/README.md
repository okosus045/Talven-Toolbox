# GameCrashReader 0.2 (Rust)
[Русский](README.ru.md)

Native egui GUI and CLI for explicitly selected Minecraft Java/Fabric crash report or latest.log text. Locates known markers, never claims automatic root-cause diagnosis.

```sh
cargo run --release -- --gui
cargo run --no-default-features -- --file example-crash.txt
cargo run --no-default-features -- --file example-crash.txt --json
cargo test --no-default-features
```

All original 13 marker categories: dependency/version constraints, Java class/runtime, heap/native memory/JVM launch, Mixin, missing classes/methods, renderer/OpenGL/GLFW, shaders/resources, world/chunk, generic crashes. Fixed allowlisted context and suggested checks only; raw logs, mod names/versions, identifiers, path/stack fragments never inserted into report. Multiple categories may match one line, up to 300 shown and further matches counted. 2 MiB strict UTF-8/BOM ordinary local file; direct symlink/reparse/UNC and NUL binary refused. GUI background read, category table/filter, select finding for fixed suggestion, explicit metadata JSON copy. No clipboard monitor.

Not a complete diagnostic or proof of root cause, and no marker is not a clean bill of health. Check original log locally at reported line; make profile/world copy before independent changes. No game launch, memory probe, network, automatic installation/removal, changes to settings/saves or uploading. Metadata line/count information can still be sensitive; review before sharing. CLI exit 0 successful scan (even with markers), 2 input error. Visual GUI and Windows execution not verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](GameCrashReader-0.2.0-native-source.zip)

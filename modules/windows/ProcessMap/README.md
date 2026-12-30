# ProcessMap — native C++17 port
[Русский](README.ru.md)

Read-only local process tree, sampled per-process RSS and CPU percentage, parent relationships with PID-reuse/cycle detection and unknown states. No process control, command lines, usernames, environment, paths, or screenshots. Windows Toolhelp basename and read-only process times/memory; Linux /proc/PID/stat only. Process names are provider-controlled; never treat them as trust evidence.

Build (Linux): `g++ -std=c++17 -O2 -pthread src/main.cpp -o ProcessMap`
or CMake: `cmake -S . -B build && cmake --build build --config Release`.
Windows MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp psapi.lib comdlg32.lib user32.lib gdi32.lib /Fe:ProcessMap.exe`.

Run:
- `ProcessMap --gui` (native Windows controls, asynchronous sample/cancel/filter/export)
- `ProcessMap --interval .5 --search explorer` (local text with context ancestors)
- `ProcessMap --json --output new.json` (aggregate only, new file)
- `ProcessMap --self-test` (synthetic graph/counter/parsing checks)

CPU percentage of one logical CPU; RSS individual and may overlap shared pages; no attribution. 0.1–3s target interval, passes capped at 8s/10k processes, unknown values explicit. Partial reports exit 2. Aggregates include no names or PIDs. Output uses exclusive creation, no destructive cleanup. Windows GUI/collector build and real hardware not verified here; Linux g++ build, synthetic checks and local Linux aggregate smoke passed. Case-insensitive filter is ASCII only. No claim of identical visual UI or performance to Python edition.

MIT.


Windows x64: successful cloud PE cross-build using Zig 0.17.1. Runtime and the actual interface on Windows remain unverified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ProcessMap-0.2.0-native-source.zip)

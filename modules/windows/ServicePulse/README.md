# ServicePulse — native C++17 port
[Русский](README.ru.md)

Local read-only status monitoring for 1–16 explicit service names. Windows queries the Service Control Manager with connect/query-status rights only; Linux runs a fixed trusted absolute systemctl path, `show` with three status properties, no shell or remote arguments, bounded output and timeout. No service starts/stops, log collection, credentials, command lines or remote access.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o ServicePulse`
CMake: `cmake -S . -B build && cmake --build build --config Release`
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp advapi32.lib comdlg32.lib user32.lib gdi32.lib /Fe:ServicePulse.exe`

- `ServicePulse --gui` native Win32 interface, exact comma-separated names, interval/sample count, start/stop, transitions and redacted JSON export.
- `ServicePulse demo.service --samples 2 --interval 5` (Linux exact .service unit; Windows use internal service name).
- `ServicePulse demo.service --json --output new.json` redacted stable aliases, explicit `--show-names` includes names.
- `ServicePulse --self-test` synthetic status/validation/privacy tests.

History up to 240 samples, 5–3600s interval between completed samples; status transitions only. Linux per-query timeout 3 seconds, output 64 KiB, cancellation terminates only owned query child. Windows SCM synchronous queries cannot necessarily be interrupted immediately; stop between queries. Unknown/permission/missing states explicit. No arbitrary backend messages in reports. JSON timestamps and status details remain visible; review before sharing. New-file export only, no deletion on failure. Native Linux build and synthetic tests verified; actual Windows build, UI and SCM not verified, real service query not required for synthetic checks. English UI, `--lang ru` adds Russian local status note (state codes unchanged).

MIT.


Windows x64: successful cloud PE cross-build using Zig 0.17.1. Runtime and the actual interface on Windows remain unverified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ServicePulse-0.2.0-native-source.zip)

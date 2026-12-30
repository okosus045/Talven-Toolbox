# BootDiary — native C++17
[Русский](README.ru.md)

Local read-only boot/shutdown timing evidence. Windows native Event Log API: query only the Microsoft-Windows-Diagnostics-Performance/Operational channel, matching provider and event IDs 100/200; render only allowlisted timing fields, not arbitrary event XML, hostname, username, SID, executable names or raw logs. Linux current boot only: /proc/uptime and fixed trusted absolute systemd-analyze time, no shell, 12s timeout. No startup or power settings changed.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o BootDiary`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp wevtapi.lib user32.lib gdi32.lib comdlg32.lib /Fe:BootDiary.exe`.

- `BootDiary gui`: native Win32 read/cancel/use as before/load before/compare/save report.
- `BootDiary snapshot --count 30 --output before.json`
- `BootDiary compare before.json after.json --output changes.json`
- `BootDiary --self-test`

1–50 Windows events, 12s best-effort collection budget, selected-value buffer capped at 64KiB per event; no arbitrary log reads. Linux current boot estimate from wallclock and uptime; shutdown unavailable. Min/unknown fields not treated as zero. Median and latest from observed durations; comparison only for distinct identifiable events with same platform and later capture. Linux boot estimates within 120s considered possible same boot. No causality inferred. UTC timestamps and sanitized timing components in reports; review before sharing. Import schema-1 JSON ≤4 MiB, validates event source/ID/platform/time/duration, no arbitrary content retained. New-file export only. Linux GCC synthetic duration/date/comparison checks verified. Windows x64 PE cross-link verified with Zig c++; actual Windows Event Log/GUI runtime untested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](BootDiary-0.2.0-native-source.zip)

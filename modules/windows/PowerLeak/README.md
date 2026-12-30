# PowerLeak — native C++17
[Русский](README.ru.md)

Read-only local battery endpoint observations and separate OS sleep clues. Windows GetSystemPowerStatus (percentage/AC/presence; capacity unavailable unless imported separately), Linux bounded power_supply sysfs. Compare snapshots without claiming continuous sleep or identifying a process responsible. No power-state/configuration changes, wake/sleep scheduling, repair, stress, background automation or external network.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o PowerLeak`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:PowerLeak.exe`.

- `PowerLeak gui`: Win32 battery endpoint read/baseline/load/compare, explicit sleep clues/cancel, XML import/local export.
- `PowerLeak snapshot --output before.json`
- `PowerLeak compare before.json after.json --output change.json`
- `PowerLeak evidence --output clues.json`
- `PowerLeak import-report existing-batteryreport.xml --output capacity.json`
- `PowerLeak --self-test`

Linux energy/charge fields only when exposed, aggregate percent weighted from complete compatible energy fields; multi-battery unknown if insufficient. Names local, not unique hardware IDs. Net loss/gain per wall-clock interval, wakes/use/charging in between cannot be excluded. No safety guarantee.
Windows evidence runs only five fixed read-only powercfg queries (/lastwake, /requests, /waketimers, /availablesleepstates, /devicequery wake_armed) through trusted System32 executable; Linux reads sleep state/mem_sleep and bounded fixed journalctl kernel suspend message counts from last 24h. Commands ≤12s/64KiB each; stop terminates only own query. Raw Windows clues can include application paths/device names: local only, review before sharing. Empty/error evidence is unavailable, not absence of wakes. Existing batteryreport XML import ≤16MiB, UTF-8/UTF-16, bounded nesting; rejects DTD/entity declarations, extracts only recognized integer capacity/cycle fields, not names/serial. Snapshot imports validated, outputs exclusive new file, no deletion. Linux synthetic endpoint/sysfs/XML/CLI fixture verified; Windows x64 cross-link verified with Zig c++, real hardware/powercfg/GUI untested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PowerLeak-0.2.0-native-source.zip)

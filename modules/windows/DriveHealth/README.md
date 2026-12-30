# DriveHealth — native C++17
[Русский](README.ru.md)

Read-only OS/controller-reported local disk evidence. No disk stress, self-test, write, repair, elevation, background monitoring, or predictive safety guarantee. Windows reads Storage PhysicalDisk / StorageReliabilityCounter via fixed trusted System32 PowerShell, no profile, trusted Storage module, bounded JSON and 35s limit. Linux fixed absolute lsblk and bounded sysfs metadata fallback (eligible whole-disk names; virtual devices can appear). Optional explicitly requested Linux-only smartctl -n standby -H -A -j against verified block device nodes; standby guard may not prevent a wake, never runs self tests. Query timeout up to 5s each and 60s total optional SMART budget. No actual SMART query in tests.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o DriveHealth`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:DriveHealth.exe`.

- `DriveHealth gui` native Win32 inspection/cancel/redacted export.
- `DriveHealth inspect --output new.json` local inventory.
- `DriveHealth inspect --json` redacted evidence.
- `DriveHealth inspect --smart` optional Linux SMART evidence, explicitly allow possible disk wake.
- `DriveHealth --self-test` synthetic JSON, SMART, sysfs and privacy checks.

Report-local Disk N labels; no serial, model, friendly name, mount/device path exported. Size, media/bus/health, reported operational states, temperature, wear, hours and available error counters separately allowlisted; unknowns remain unknown. Linux rotational flag does not prove SSD technology. Only disk-specific hwmon drivetemp/nvme used; no other temperature guessed. NVMe percentage used and wear are usage estimates, not remaining lifespan. SMART return bits 0–2 mark partial evidence; failure report not inferred solely from missing data. At most 32 disk rows, 2 MiB query output. Export creates a new file without destructive cleanup. Linux GCC synthetic tests; Windows x86-64 PE cross-link verified with Zig c++, real Windows GUI/Storage runtime and real disk hardware remain untested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](DriveHealth-0.2.0-native-source.zip)

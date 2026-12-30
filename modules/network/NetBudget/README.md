# NetBudget 0.2.0 — native C++17 port

[Русский](README.ru.md)

Observe local byte counters for one explicitly selected network interface. No packet capture, payload inspection, process or address enumeration, remote host contacts, speed-test traffic, configuration changes or credentials.

## Build and run

C++17, CMake 3.16+, platform SDK and a C++ toolchain. No Python runtime is needed (optional integration test script uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
# Linux direct build:
g++ -std=c++17 -O2 -pthread src/main.cpp -o netbudget
./netbudget list
./netbudget analyze examples/manual.synthetic.csv --counter-bits 32 --json
./netbudget monitor eth0 --samples 12 --interval 5 --json
python tests/check_cli.py ./netbudget
```

On Windows use the compiled `NetBudgetDesktop.exe` GUI (no .cmd launcher), or `netbudget.exe gui`; CLI commands remain available from the console. Native Win32 controls permit explicit interface selection, session start/stop, manual CSV import, rate graph, copy summary and new-only JSON report. Linux is CLI-only in this release. macOS live monitor, psutil backend and prior Tk GUI are not carried forward. GUI labels currently English; documentation is bilingual.

## Semantics

- Linux sysfs: selected interface rx_bytes/tx_bytes and ifindex checked before/after. Windows: native IP Helper `GetIfTable2`, selects exact interface alias from the local table, only chosen row retained; uses InOctets/OutOctets and LUID/index hint. No PowerShell or Python dependencies. Windows adapter APIs can internally enumerate local counters for all interfaces; no other row is retained in the report.
- 1–240 live samples, interval 1–3600 seconds, actual steady clock elapsed. Stop prevents new samples and interrupts waiting; current OS query may finish first. Interface labels are displayed locally only. A single sample is baseline only.
- Manual regular non-linked CSV ≤256 KiB and ≤1000 samples: exact header `seconds,rx_bytes,tx_bytes[,identity]`; finite increasing seconds, nonnegative unsigned 64-bit counters, optional 32/64 declared width, optional opaque identity. Use stable user-controlled files: this is not an OS sandbox against concurrent replacement.
- Exact deltas and arbitrary-length decimal totals (no uint64 total overflow). Possible wraps only when old near top 5% and new near bottom 5% of known width; candidates excluded from totals, never automatically corrected. Any decrease, gap, identity/width change breaks continuity. Unknown identity noted; counters may wrap/reset without observable decrease.
- JSON preserves exact unsigned decimal values, counters, intervals, rates, generic statuses and totals, omits interface alias/raw identity. Consumers using floating-point JSON numbers may lose integer precision above 2^53. Reports are local; GUI writes a new file without overwriting existing files. Review metadata before sharing.
- Not a throughput proof or ISP billing meter; local/virtual/loopback/overhead may count. Missing intervals are not estimated. RX/TX sampling may not be atomic. Native report has elapsed seconds rather than previous UTC sample timestamps.

CLI exit 0 successful sample/parse, 1 unavailable or failed samples, 2 invalid input/backend, 130 OS interrupt on POSIX.

## Verification

Built with Linux g++ and executed 11 native self-test assertions plus CLI integration against the existing synthetic fixture: exact RX 1150, TX 700, 3 observed and 3 excluded intervals, wrap candidate 66 excluded, privacy checked. Cloud interface list unavailable (no live counter sample); Windows SDK/compiler and graphical display unavailable, so Win32 code and real GUI not built/run here. No user system/network changes.

MIT.


Windows x64: successful cloud PE cross-build using Zig 0.17.1. Runtime and the actual interface on Windows remain unverified.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](NetBudget-0.2.0-native-source.zip)

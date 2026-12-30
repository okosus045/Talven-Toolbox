# CableCheck 0.2.0 — native C++17

[Русский](README.ru.md)

Compare local USB snapshots before/after a safely changed cable or port. Reports negotiated USB data speed only if the OS actually supplies it. Unknown is not treated as slow.

## Build & run

C++17, CMake 3.16+, platform SDK. No Python or PowerShell runtime; optional integration test script uses Python.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
# Linux direct build:
g++ -std=c++17 -O2 -pthread src/main.cpp -o cablecheck
./cablecheck scan --json
./cablecheck scan --save before.json
./cablecheck scan --save after.json
./cablecheck compare before.json after.json
./cablecheck compare examples/before.synthetic.json examples/after.synthetic.json
python tests/check_cli.py ./cablecheck
```

On Windows use compiled `CableCheckDesktop.exe` (native Win32 GUI, no .cmd) or `cablecheck.exe --gui`. Capture current, Set baseline, safely change cable/port (eject storage first), capture again, Compare. An earlier baseline can be explicitly loaded, current snapshot saved new-only. Cancel checks between local inventory entries; current OS call may finish first. Linux is CLI-only; previous Tk UI and other OS backends not carried forward. GUI currently English; docs bilingual.

## Evidence

- Linux: kernel sysfs USB device directory, vendor/product IDs, device/manufacturer labels, topology, authorization state, reported speed (Mbit/s), descriptor USB revision and MaxPower. Interface records excluded, root hub speed suppressed (bus capability is not peripheral negotiated speed). No serial attribute read.
- Windows: SetupAPI present USB enumerator, physical records/root hubs, VID/PID where available, manufacturer/friendly name, location paths/info, ConfigManager status. Composite interface instance records excluded. Serial-bearing device instance IDs may be returned transiently by Windows for classification, but only vendor/product and topology-derived key retained; trailing instance component discarded. No negotiated USB speed, revision or descriptor MaxPower via this backend; Unknown is explicit. No driver installation/modification.
- 4096 inventory entries, bounded attributes; incomplete status for unavailable/partial/cancelled queries. Windows topology key may be ambiguous when missing/repeated; a move can appear removed/added. Comparisons keep exact identical records, unambiguous single-key metadata changes and additions/removals; repeated keys marked ambiguous and unmatched repeated records shown separately. Compare the same computer/OS; different backend or incomplete inventory flagged non-comparable for confident interpretation.
- Native JSON schema 2 is a bounded own-format snapshot (ordered object fields, device arrays: key, vendor, product, manufacturer, label, topology, speed, revision, max_power, state, root-flag). Old Python v0.1 format is not directly loaded. Local labels/IDs/topology may reveal hardware; review before sharing. New-only export (POSIX mode 0600) never overwrites existing data.
- No measurement of charging watts, current/voltage, actual throughput, cable certification or signal quality. Descriptor MaxPower is not measured current; USB revision is not negotiated speed. No writes/transfers/stress tests/network requests. Differences do not prove cable causation.

Use stable ordinary local snapshot files you control. File bounds and link skipping help avoid unexpected sources but do not constitute an OS sandbox against concurrent hostile directory replacement.

CLI exit 0 complete scan or comparable comparison; 1 partial/unavailable/incompatible result; 2 invalid input/I/O.

## Verification

Linux g++ compiled, 14 native assertions including synthetic sysfs with root/interface handling and serial omission; synthetic CLI comparison (480→5000 Mbit/s) passed. Local cloud USB sysfs query unavailable, reported incomplete. Zig 0.17.1 cross-compiled x86_64 Windows GUI and CLI PE executables; GUI subsystem verified. No Windows/Wine runtime: actual physical USB capture or visual GUI not executed. No user hardware/network accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](CableCheck-0.2.0-native-source.zip)

# DisplayInfo 0.2.0 — native C++17

[Русский](README.ru.md)

Read-only OS display report and optional explicitly selected EDID binary validation. No display resolution, refresh, scale, brightness, registry, firmware or monitor settings changed. No pixel-speed, latency, throughput or aggressive hardware tests.

## Build/run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o displayinfo
./displayinfo live --json
./displayinfo edid --file examples/synthetic.edid --json
./displayinfo edid --file examples/synthetic.edid --output report.json
python tests/check_cli.py ./displayinfo
```

Windows: compiled DisplayInfoDesktop.exe (Win32 without .cmd), or displayinfo.exe gui. Refresh live report, select output, Cancel, Open explicitly selected EDID binary and save new JSON. No automatic hardware query or EDID extraction. Linux CLI-only; previous Tk interface not carried forward. Native GUI currently English, docs bilingual.

## Evidence and limits

- Windows: EnumDisplayMonitors, GetMonitorInfoW, EnumDisplaySettingsW current/driver-listed modes and geometry; GetScaleFactorForMonitor dynamically loaded from system Shcore when available. Driver-reported integer Hz (0/1 unknown); scale is OS preference, not physical DPI. Generic internal monitor labels, session/virtual/mirrored outputs may differ from physical panels.
- Linux: fixed trusted xrandr --current --query, status/geometry/physical size and starred mode rates; no xrandr property/raw EDID query. Xwayland may be virtual. Read-only DRM connector status/enabled/modes; mode names do not establish active timing, refresh or scale. Separate source labels not merged. No per-monitor scale inference.
- 64 combined outputs, 512 modes/output; xrandr subprocess at most 4 seconds/1 MiB. Stop terminates owned xrandr child and prevents new enumeration. Windows/DRM system query may finish later. Headless/unsupported environments can report unavailable, not proof of no physical monitor.
- EDID explicit regular non-linked binary ≤32768 bytes. Validates 128-byte header, length, block checksums and extension count; valid base declarations can remain if extension invalid. Manufacturer/product code, version, physical size, digital bit depth when applicable, standard/base detailed timing and checksum-valid CTA detailed timing. Invalid checksum blocks do not contribute timing declarations. No serial fields, free-text descriptors or raw EDID emitted; sample fixture is synthetic. Interlaced descriptor active lines as encoded, rate unknown. Not a complete semantic EDID/CTA/DisplayID validator; no VIC data block decode, checksum does not authenticate identity.
- Geometry is desktop layout, not active scanout proof. Active HDR/VRR, panel response time, actual refresh, latency and brightness are unknown. Missing values null/Unknown, not zero.
- Reports may include connector labels and manufacturer/product code; review before sharing. Explicit new-only JSON (POSIX mode 0600), no overwrite or telemetry. Use ordinary stable files you control; file bounds/link checks do not constitute an OS sandbox against concurrent replacement.

CLI exit 0 reported live outputs / valid EDID, 1 unavailable or validation failed, 2 invalid input/I/O.

## Verification

Linux g++ compiled, 12 native assertions (EDID header/checksum/extension/CTA timing, bit depth, privacy, Xrandr fixture/geometry) and synthetic EDID CLI/new-only output checks passed. Actual local cloud display query reported unavailable (zero outputs), not physical evidence. Zig 0.17.1 cross-compiled Windows x64 CLI+GUI PE, GUI subsystem verified. No actual Windows/Wine or visual GUI execution. No user's PC accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](DisplayInfo-0.2.0-native-source.zip)

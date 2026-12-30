# WiFiSurvey 0.2.0 — native C++17

[Русский](README.ru.md)

Observe **existing Wi-Fi connection status** and finite samples over time. No nearby network/AP scanning, joining/disconnecting, credential/profile listing, packet capture, adapter changes, speed test or internet probes.

## Build & run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o wifisurvey
./wifisurvey --samples 1 --json
./wifisurvey --samples 12 --interval 10 --output report.json
./wifisurvey --show-identifiers
python tests/check_cli.py ./wifisurvey
```

Windows: compiled WiFiSurveyDesktop.exe (Win32 without .cmd) or wifisurvey.exe --gui. Check once, Start monitor, Stop, per-adapter chart (choose RSSI or signal percent), local identifier reveal, redacted copy/save. No automatic capture. 1–240 samples, 5–3600 second interval after completed sample, actual monotonic elapsed and UTC observation time. No background collection after stop/close. Linux CLI-only; old Tk and nmcli fallback not carried over. Native UI English, docs bilingual.

## Evidence and safety

- Windows: WLAN API WlanEnumInterfaces and WlanQueryInterface only current connection and current channel number; no network enumeration, scan, profile list/password calls, connection/config changes. Current connection reports state, signal percent, RX/TX PHY rates when available, local SSID/BSSID; no RSSI conversion, no profile-name field accessed. Channel only when exposed, frequency/band unknown if not provided. Location/status access denied recorded without bypass. OS call may finish after Stop.
- Linux: trusted fixed iw dev and iw dev <validated managed interface> link status commands, no shell; 4-second listing and 3-second link query, max16 adapters, 1 MiB process-output cap, cancellation terminates owned child. If inaccessible, optional /proc/net/wireless adapter-presence fallback explicitly partial; driver-dependent raw quality/level is not converted into dBm or percent. No forced scan. iw availability depends on system.
- Signal RSSI (dBm) and percent distinct; missing not zero. Known frequency mapping gives channel/band only when numbering matches. Link rates are PHY rates, not throughput. Connected does not prove internet connectivity; low-signal hints (≤−75 dBm or ≤35%) suggest investigation, not a cause or performance verdict.
- Compare adjacent observed adapters: state/channel/frequency/band, SSID/BSSID change booleans, ≥5 dB RSSI, ≥10 percentage points, ≥30% rate change (minimum 1 Mb/s). Missing values not compared; 240 retained change records. Some changes between samples missed. Chart uses sample-index spacing, gaps for missing metrics, no conversion.
- JSON and copy/export **always redacted**: no SSID, BSSID, interface names, hardware addresses, GUIDs or profile names. Generic stable-within-report adapter labels, state/status, UTC times/radio metrics and change types only. Local text reveal explicitly requested; review radio metadata before sharing. Explicit new-only reports (POSIX 0600), no overwrite/telemetry.

CLI exit 0 all selected status reads complete (not health guarantee), 1 incomplete/denied/unavailable, 2 invalid input/I/O or unsupported GUI, 130 interrupted.

## Verification

Linux g++ compiled; 14 native assertions (managed-interface parser, RSSI/rates, frequency bands, changes/thresholds, missing fields, redaction, cancellation), CLI validation and local status-only/redacted new-export tests passed. Cloud has no usable Wi-Fi backend; status explicitly unavailable. Zig 0.17.1 cross-compiled Windows x64 CLI and GUI PE; GUI subsystem verified. Actual Windows/Wine and Wi-Fi hardware/visual operation unverified. No user system/network touched.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](WiFiSurvey-0.2.0-native-source.zip)

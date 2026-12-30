# AudioDoctor 0.2.0 — native C++17

[Русский](README.ru.md)

Read-only audio endpoint diagnosis with no microphone recording. See default devices, virtual-cable label hints, monitor inputs and routing questions worth checking. No device-setting changes, driver installation, software injection or audio stream capture.

## Build/run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o audiodoctor
./audiodoctor --json
./audiodoctor --show-device-names
./audiodoctor --output report.json
python tests/check_cli.py ./audiodoctor
```

Windows: compiled AudioDoctorDesktop.exe (native Win32, no .cmd) or audiodoctor.exe --gui. Scan, Cancel, optional local labels, redacted copy/save and **explicit** Test output. No automatic inventory/playback. Linux CLI-only; prior Tk/macOS playback not carried over. UI English, documentation bilingual.

## Evidence and output test

- Windows Core Audio MMDevice COM enumerator, render/capture endpoint metadata, device state, friendly label and default roles (console, multimedia, communications). Uses only GetId/metadata/default queries; no audio client or microphone opened. Internal raw IDs discarded from reports. Current OS call may finish after cancellation.
- Linux trusted fixed pactl list sinks/sources, get-default-sink/source and info fallback, C locale, bounded 6-second calls and 1 MiB output, cancel terminates owned query child. Parses only endpoint name/description/state/default/monitor relation. Command returns more metadata internally which is not retained/exported. Up to 256 endpoints per direction. Follows the configured Pulse-compatible (possibly remote) server; no additional remote probes. Missing backend is incomplete, not evidence of no devices.
- Suspended/idle can be normal; virtual names heuristic, monitor input separate. Different communications/multimedia defaults suggest checking the call app. Virtual cable labels suggest comparing source output/receiver input, but do not prove audio route or driver identity. App-specific routing, mute, volume, permission state, signal level, physical sound and wiring are not measured.
- Explicit audiodoctor --tone or GUI confirmation plays original non-musical 440 Hz, 0.65 s, 5% digital amplitude, fade in/out. Lower hardware volume first if needed. Windows PlaySound memory WAV, Linux configured paplay output (bounded 5 seconds). Only playback route, no microphone, no recording, no settings changed. API success is not proof of audibility; GUI asks whether you actually heard it. Output could be virtual/remote as already configured.
- Default JSON and GUI copy/save always generic device labels; CLI --show-device-names is a deliberate local display override (explicit output-file export still redacted). Raw endpoint IDs never exported. Metadata may reveal broad hardware use; review before sharing. Explicit new-only JSON (POSIX 0600), no overwrite/telemetry.

CLI exit 0 complete inventory or playback command succeeded (not health/audibility proof), 1 incomplete/unavailable/playback failed, 2 invalid command/I/O, 130 interrupted inventory.

## Verification

Linux g++ compiled; 14 native assertions including Pulse fixture, virtual/monitor roles, missing defaults, unknown backend, redaction, PCM header/amplitude/fades and cancellation before playback. CLI metadata-only redacted/new-only export checks passed. Actual cloud audio server unavailable, returned incomplete, no playback attempted. Zig 0.17.1 cross-compiled Windows x64 CLI and GUI PE; GUI subsystem verified. No Windows/Wine live MMDevice/playback or visual GUI testing. No user microphone/audio/PC accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](AudioDoctor-0.2.0-native-source.zip)

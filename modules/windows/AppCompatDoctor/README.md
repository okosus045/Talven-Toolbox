# AppCompatDoctor 0.2.0 — native C++17

[Русский](README.ru.md)

Read-only static Windows PE header and direct import inspection. Architecture, PE32/PE32+, subsystem, DLL flag, ordinary and delay-import names, optional explicit target-folder candidates. **Never loads or executes PE images.** Not a Windows loader, compatibility oracle, malware detector or safety verification.

## Build/run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o appcompatdoctor
./appcompatdoctor inspect examples/synthetic-pe.bin --json
./appcompatdoctor inspect program.exe --target ./package --output report.json
python tests/check_cli.py ./appcompatdoctor
```

On Windows use compiled AppCompatDoctorDesktop.exe (native Win32, no .cmd) or appcompatdoctor.exe gui. Select a PE file and optional nonrecursive target folder, Inspect, Cancel and save new JSON. Linux CLI-only; previous Tk UI not carried forward. UI English, documentation bilingual.

## Evidence & limits

- PE DOS/COFF/optional headers, section RVA-to-file mappings including ambiguities and raw backing, ordinary/delay descriptors, ASCII safe basename candidates and zero terminator. Delay VA/RVA handled where representable. Malformed imports mark incomplete and preserve prior detected names; unsupported header fails. No thunk/symbol execution or disassembly. Synthetic sample contains metadata only, no executable code/entry point.
- File 64 bytes–512 MiB, individual reads ≤64 KiB, optional headers ≤4096 bytes, 96 sections, 2048 descriptors each normal/delay table, 255-character import basename. Never reads entire image to analyze it. Only explicit selected paths, ordinary file/ancestor checks, descriptor identity/size/version verification before/after; Windows opens reparse point without following and refuses non-regular file. Use ordinary stable paths you control; checks do not constitute OS sandbox against concurrent hostile directory replacement.
- Target directory explicitly selected, nonrecursive, 20,000 entries cap, case-insensitive ASCII matching. Only matching PE candidate headers read: same/different machine, unknown/hybrid architecture, non-DLL, ambiguous, unreadable/partial, missing from selected folder only. System-like DLLs/API-set contracts explicitly unresolved. No automatic repair/download, PATH/KnownDLLs/SxS/API schema emulation, transitive/dynamic imports, CLR, signatures, exports or symbol checking. Matching machine/header is not proof of loadability.
- JSON stores input basename, import names, observed fields/statuses; no absolute input/target paths (non-ASCII basename bytes replaced with ? conservatively). Review before sharing. Explicit new-only reports (POSIX mode 0600), no overwrite/telemetry.

CLI exit 0 direct import coverage complete, 1 incomplete, 2 invalid image/I/O, 130 cancellation. Target candidate findings do not establish Windows loader behavior.

## Verification

Linux g++ compiled; 11 native assertions (static synthetic metadata, import/delay, malformed/unbacked/unterminated name, target matching, path privacy, cancellation), CLI fixture/static report/redacted/new-only export checks passed. Zig 0.17.1 cross-compiled x64 Windows CLI and GUI PE; GUI subsystem verified. No actual Windows/Wine or visual GUI testing. No inspected file executed, no user data accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](AppCompatDoctor-0.2.0-native-source.zip)

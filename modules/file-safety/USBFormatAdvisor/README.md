# USBFormatAdvisor 0.2.0 — native C++17

[Русский](README.ru.md)

**Will these files fit your USB?** Read-only metadata preflight for an explicitly selected source file/folder and manually entered target filesystem, free capacity and allocation unit. No device enumeration, volume/free-space query, formatting, copying, deleting, disk-management or raw device access.

## Build/run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o usbformatadvisor
./usbformatadvisor ./photos --filesystem FAT32 --free-gib 14.5
./usbformatadvisor ./folder --filesystem NTFS --free-bytes 5000000000 --cluster-kib 4 --json --output estimate.json
python tests/check_cli.py ./usbformatadvisor
```

Windows: compiled USBFormatAdvisorDesktop.exe (native Win32, no .cmd) or usbformatadvisor.exe gui. File/folder selection, target FAT32/exFAT/NTFS/other, free GiB manually entered, cluster KiB example, Estimate, Cancel and new-only JSON. Local relative-path observations; export redacted by default, explicit include-paths requires confirmation. Linux CLI-only; previous Tk UI not carried forward. Native UI currently English, docs bilingual.

## What is checked

- Exact FAT32 per-file maximum 4,294,967,295 bytes (4 GiB minus one); larger file is a known blocker even if capacity sufficient. No inferred exFAT/NTFS/device-specific compatibility.
- Logical sizes and count of regular files, largest file, directory count, sum of upward per-file cluster rounding. Empty files round to zero. Decimal-string integer totals avoid uint64 overflow. Capacity is user-entered nonnegative bytes up to signed 64-bit max or binary GiB (up to 9 fractional digits, exact truncation to bytes). Assumed allocation unit power of two 1–4096 KiB; 32 KiB default only example.
- Logical bytes exceeding user-entered free space are risk; rounded allocation exceeding free is estimate warning. Partial inventory cannot claim fit. No actual directory metadata, sparse allocation, compression, deduplication, filesystem overhead or free-space changes measured. Hardlink entries count per path.
- Conservative Windows-style reserved names, invalid characters, component/relative UTF-16 length, ASCII casefold/trailing dot/space collisions. Non-ASCII names explicitly flagged for Unicode portability review (full Unicode NFC/casefold collision algorithm not implemented in the native port). Unknown destination prefix and application path limit. These are review hints, not all-filesystem validation.
- Selected ordinary stable file/folder metadata only, no file contents read. Link/reparse/special/unreadable/depth/cancel skips mark partial. 50,000 entries, depth 32, at most 2,000 detailed observations plus aggregate counts. No sandbox against concurrent hostile directory replacement; use ordinary stable paths you control.
- No absolute source root in reports. Optional --include-relative-paths reveals relative names (invalid bytes sanitized); default JSON/stdout excludes paths. Review sizes and any opted-in names before sharing. Explicit new-only report (POSIX 0600), no overwrite. A failed write may leave a new partial report. No automatic drive writes/formatting.

CLI exit 0 complete with no known risk-level finding (warnings may remain), 2 risk or incomplete inventory, 1 invalid input/scan/error. This is not a copy guarantee, formatting recommendation or device-health test.

## Verification

Linux g++ compiled, 15 native assertions (exact FAT32 boundary, GiB/cluster, large integer totals, portability/privacy/cancellation) and CLI sparse-metadata test (4 GiB logical sparse file, no large payload), collisions, link skip, redaction and new-only export passed. Zig 0.17.1 cross-compiled Windows x64 CLI+GUI PE, GUI subsystem verified. Actual Windows/Wine and visual GUI operation unverified; no user machine/device touched.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](USBFormatAdvisor-0.2.0-native-source.zip)

# FileLockInspector — native C++17
[Русский](README.ru.md)

Explicit selected-file, read-only usage evidence. No process termination/restart, file contents, handle duplication, memory inspection, command lines or environment. Windows Restart Manager start/register/list/end only, plus Toolhelp basename and query-limited creation-time matching for reported PIDs. Unavailable names stay unknown, not arbitrary application labels. Linux /proc FD metadata matched by exact device+inode and bounded /proc/locks, matching process comm names only.

Build Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o FileLockInspector`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp rstrtmgr.lib user32.lib gdi32.lib comdlg32.lib /Fe:FileLockInspector.exe`.

- `FileLockInspector --gui` native Win32 select/inspect/cancel/local export.
- `FileLockInspector path/to/local.txt --json --seconds 5 --max-fds 100000`
- `FileLockInspector path/to/local.txt --output new.json` explicit new-file export.
- `FileLockInspector --self-test` synthetic lock table and evidence checks.

Only regular files, no direct UNC or final/ancestor links/reparse points; Windows remote drive type rejected, mapped/unusual mounts not exhaustively identified. Select genuinely local file. Linux 4096 processes/1M max FDs/60 seconds, default 100k FDs/5s; metadata only. Windows RM up to 4096 rows, five bounded list attempts, synchronous calls may delay stop. No proof of exclusive lock or of unlocked file when no match; restricted descriptors, races, mappings, namespaces and other lock mechanisms may be invisible. File identity rechecked after scan. Report contains selected path and matching PIDs/names; inspect before sharing. Export exclusive, no deletion on failure. Linux GCC and synthetic checks verified; Windows x86-64 PE cross-link verified with Zig c++; actual GUI and RM runtime unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FileLockInspector-0.2.0-native-source.zip)

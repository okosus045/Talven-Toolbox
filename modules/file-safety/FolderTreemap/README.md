# FolderTreemap — native C++17
[Русский](README.ru.md)

Metadata-only scoped folder tree and squarified size map. No file contents, hashes, deletion, modification, command execution or network.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o FolderTreemap`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib shell32.lib ole32.lib /Fe:FolderTreemap.exe`.

- `FolderTreemap --gui`: native Win32 folder picker, cancel, GDI rectangle map (click directory/Other to drill down, Up), metadata summary, explicit local export.
- `FolderTreemap chosen-folder --max-entries 80000 --max-depth 64 --json --output new.json`
- `FolderTreemap --self-test`

Only explicitly selected local real directory; reject linked/reparse ancestors/direct remote Windows drives, skip link/special entries and detected different-device mounts. Metadata rechecked per directory; this is not a guarantee against hostile concurrent relocations or same-device bind mounts. Choose trusted local folder. 80k entries, depth64, issue examples capped at2000; partial states explicit. Logical bytes count every file entry, including hard links. Linux allocated blocks from stat where available, not unique disk use; Windows allocated bytes unknown (nonempty directories), no inference from logical size. Directory and extension categories descriptive only. Map area proportional to logical size, up to 80 visible tiles with grouped remainder; zero-byte items remain in report but not plotted. Relative paths in JSON, review before sharing; output outside measured folder, exclusive new file without destructive cleanup. Linux metadata fixture, treemap bounds and synthetic CLI verified; Windows x64 cross-link verified with Zig c++, real Windows GUI/file system not tested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](FolderTreemap-0.2.0-native-source.zip)

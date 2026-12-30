# WorldAudit — native C++17
[Русский](README.ru.md)

Static read-only Minecraft Java Anvil world structure audit of **one explicitly selected closed local world**. Never repairs, deletes, writes, decompresses chunks, executes NBT, contacts network, opens Minecraft or starts a server. Close the game/server first.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o WorldAudit`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib shell32.lib ole32.lib /Fe:WorldAudit.exe`.

- `WorldAudit --gui`: native Win32 folder picker, closed-world confirmation, region limit, inspect/cancel, local JSON export outside world.
- `WorldAudit closed-world-folder --max-regions 512 --json`
- `WorldAudit --self-test`

Bounded structure checks: level.dat first 10 bytes/magic only, region/entities/poi folders in overworld/DIM/custom dimensions, 8192-byte Anvil header, valid location entries, sector allocation bounds/overlaps, 5-byte allocated chunk prefixes (length/compression marker), external .mcc presence/size metadata only. No chunk payload or NBT validation. Region file identity/size/timestamps rechecked after inspection; changed files skipped. Known active/unknown session.lock skips/stops audit; Linux F_GETLK read-only conflict query, Windows temporary nonblocking shared one-byte lock probe immediately released. Not-observed/absent does not prove world is closed; other lock mechanisms/races possible. No file data written.

1–10000 regions default512; 100k directory entries, 4096 custom dirs, depth12; 2000 issue examples, counts retained. Reject linked/reparse ancestors/direct remote drive, detected different-device mounts, region files/sidecars not regular. Path checks are not a guarantee against hostile concurrent relocations; choose trusted local closed world. Output relative paths/chunk positions only; GUI export checks destination directory outside selected world by ancestor identity, exclusive new file. CLI stdout; redirect outside world. Exit 0 complete with no structural errors, 1 complete with structural errors, 2 partial/inaccessible. These checks do not prove all chunk content intact or guarantee gameplay; back up worlds yourself. Linux synthetic Anvil fixtures and CLI verified; Windows x64 cross-link verified with Zig c++, real Windows GUI/live worlds not tested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](WorldAudit-0.2.0-native-source.zip)

# OpenFix 0.2.0 — native C++17

[Русский](README.ru.md)

Identify an explicitly selected file by common signatures, inspect bounded structural evidence and suggest an application category. Never launches, unpacks or executes inspected files. Optional explicit **new extension-corrected copy**, not content repair.

## Build/run

C++17, CMake 3.16+, platform SDK. Linux uses OpenSSL libcrypto for SHA-256; Windows uses native BCrypt. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -lcrypto -o openfix
./openfix picture.bin --json
./openfix picture.bin --copy picture.png
./openfix picture.bin --output diagnosis.json
python tests/check_cli.py ./openfix
```

Windows: compiled OpenFixDesktop.exe (Win32 without .cmd), or openfix.exe gui. Choose file, Inspect, Cancel, save JSON, optional Save corrected NEW copy (explicit confirmation). No automatic opening. Linux CLI-only; previous Tk UI not carried forward. Native UI English, documentation bilingual.

## Supported evidence

- PNG signature, bounded full chunk CRC/bounds, IHDR dimensions, IDAT/IEND. JPEG segment markers/frame dimensions/start-of-scan/final EOI, no entropy decoding. GIF dimensions/trailer. BMP header size/pixel offset. WebP RIFF size, WAV RIFF/fmt/data bounds. PDF header/EOF/startxref offset. These are static structural clues, not complete image/audio/document validation.
- ZIP bounded EOCD/central-directory metadata, unusual member paths and extreme compression clues. DOCX/XLSX/PPTX layout names are indicators, not full document validation. No extraction, decompression or archive payload CRC checking. ZIP64/multi-disk unsupported (partial).
- UTF-8/UTF-16 BOM text; JSON bounded syntax checker (depth 64, 1,000,000 value tokens), no interpretation. PE/ELF signature and minimal header evidence only, never correction copy or execution.
- Recognized = supported checks passed, partial = not fully checked, suspect = specific structural issues, unknown = no supported match. No safety/authenticity/openability guarantee.
- Explicit ordinary file only, header/individual read bound ≤64 KiB, body/prefix budget 32 MiB, ZIP central directory ≤8 MiB /4096 entries, PNG chunk cap. Metadata/descriptor identity/size/version checked before/after, links/reparse/special files refused. Use stable ordinary paths you control; not an OS sandbox against concurrent malicious replacement.

## Explicit corrected copy and reports

Copy is available only for supported non-executable, fully checked recognized extension mismatches ≤32 MiB (stricter than Python v0.1 partial-copy allowance). Inspect hashes candidate, reopens and revalidates source on copy, checks same bytes/hash and identity before/after. Destination must have matching extension and **be new**, ordinary ancestor directory, exclusive create (POSIX 0600, Windows CREATE_NEW). Writes bounded source bytes, flushes/readbacks same descriptor, verifies SHA256 and byte equality, checks destination identity/size. Never renames/removes/overwrites original or opens the resulting file. Failed/cancelled copy may leave a newly created partial file; not automatically deleted to avoid uncertain path deletion. No copy offered for Text/PE/ELF/suspect/partial/unknown. It is not content repair or proof that the file is safe.

JSON includes basename (non-ASCII bytes conservatively replaced with ?) but not absolute path, detected type/evidence/issues. Review before sharing. Explicit new-only report; no overwrite/network/telemetry.

## Verification

Linux g++ compiled, 15 native assertions including PNG CRC/JSON/UTF16, archive path hint, verified SHA256 copy/no overwrite/wrong extension/source mutation/PE refusal, cancellation/path redaction. Integration CLI synthetic valid PNG, ZIP traversal declaration, OOXML layout, GIF/PDF, new copy/hash and report no-overwrite checks passed. Zig 0.17.1 cross-compiled Windows x64 CLI+GUI PE; GUI subsystem verified. Actual Windows/Wine and visual GUI unverified. No user files or execution accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](OpenFix-0.2.0-native-source.zip)

# ElfHeaderInspect 0.1.0

Read-only ELF32/ELF64 identification, endianness, type, architecture, program/section table extents and extended-count support. Maximum 16 MiB. No executable loading or runtime/completeness claims. Select stable local file; rejects symlinks/reparse components.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `ElfHeaderInspect /tmp/sample.elf`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

# FileMagicCatalog 0.1.0

Reads first at most 64 bytes of explicit stable selected local regular file, hints at PNG/JPEG/GIF/ZIP/PDF/ELF/MZ/GZIP/RIFF WAVE/WebP/SQLite signatures. Does not print raw bytes or file path. Links/reparse components rejected, no parsing payload, execution, validation or security verdict.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `FileMagicCatalog /tmp/sample.magic`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

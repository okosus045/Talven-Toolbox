# PESectionInspect 0.1.0

Read-only PE32/PE32+ section metadata, machine, entry RVA and raw extents. Flags overlaps and out-of-file/header extents. Maximum 16 MiB, 96 sections. Rejects links/reparse components; select stable local file. Does not load or inspect section payloads, verify signatures or establish executability.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `PESectionInspect /tmp/sample.exe`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

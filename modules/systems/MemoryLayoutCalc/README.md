# MemoryLayoutCalc 0.1.0

Manual sequential field layout using explicit size/alignment and power-of-two packing limit. Each field aligned to min(input alignment, pack); final size aligned to largest effective alignment. Offsets and padding; no actual compiler ABI claim.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `MemoryLayoutCalc "flag:1:1;value:8:8;count:4:4" 8`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

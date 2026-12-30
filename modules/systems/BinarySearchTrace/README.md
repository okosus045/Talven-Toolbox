# BinarySearchTrace 0.1.0

Sorted signed integer list up to 256 values; lower/upper bound interval traces, result occurrence count, insertion index and comparisons. Bounds validated against standard library. Rejects unsorted input.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `BinarySearchTrace "1,3,3,3,7,9" 3`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

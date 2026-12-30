# HexPatchPreview 0.1.0

Compare pasted hexadecimal byte blobs by offset (up to 8192 input characters per blob), report changed shared offsets, appended bytes, removed tail bytes, first 256 differences. Does not perform patching or infer insertions, no writes or execution.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `HexPatchPreview "00 1A FF" "00 1B FF 26" 0`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

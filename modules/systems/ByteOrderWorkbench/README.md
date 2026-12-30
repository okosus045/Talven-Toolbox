# ByteOrderWorkbench 0.1.0

Strict 1/2/4/8-byte hexadecimal input, both endian unsigned and signed two's-complement decoding, numeric hex representation and reversed byte order. No memory or file access.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `ByteOrderWorkbench "78 56 34 12"`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI cross-build only; actual runtime not verified. Linux CLI and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

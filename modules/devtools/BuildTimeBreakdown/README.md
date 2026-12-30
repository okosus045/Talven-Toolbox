# BuildTimeBreakdown 0.1.0

Local selected CSV with exact columns stage,seconds, optional header; generic ASCII stage labels only (not paths). Aggregates repeated stages and sorts descending by total work. No quoted fields, no compilation or wall time inference. Input <=1 MiB and 10,000 rows; do not use a file being concurrently changed. Symlinks/reparse paths rejected by metadata checks.

## Build and use

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI example: `BuildTimeBreakdown "/tmp/build-timings.csv"`

Absolute file path; fixture content: stage,seconds then compile,2.5 and link,1 on separate lines.

`--help` lists arguments, `--self-test` tests core, `--gui` opens native Windows controls (also default with no arguments on Windows).

Windows Win32 GUI is source and cross-build tested only; actual runtime not verified. Linux CLI runs and synthetic self-tests are supported. Data stays local; no networking or system settings modifications.

MIT.

# UpdateLens — native C++17
[Русский](README.ru.md)

Compare **two explicitly trusted direct executables** on your own machine with bounded sequential A/B runs and sampled direct-child measurements. No shell, download, automatic unknown app execution, input replay, startup optimization, stress test, cache flush, process-tree killing or GPU attribution. Selected programs run with your permissions and may themselves modify files, use network or launch descendants: do not select installers, updaters or unknown/untrusted applications.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o UpdateLens`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp psapi.lib user32.lib gdi32.lib comdlg32.lib /Fe:UpdateLens.exe`.

- `UpdateLens gui`: native Win32 A/B file chooser, one literal argument per line, explicit trust checkbox + confirmation, rounds/timeout/interval, compare/cancel/export. Trust resets after path/argument changes and completed runs.
- `UpdateLens compare --before /absolute/trusted-old --after /absolute/trusted-new --trusted-executables --rounds 2 --timeout 5 --interval .1 --output new.json`
- Repeat `--before-arg=--flag` / `--after-arg=--flag` for literal arguments. No shell interpretation.
- `UpdateLens --self-test` tests only this executable's harmless bounded sleep fixture on Linux; synthetic stats on Windows.

Absolute local regular executable paths, no links/reparse ancestors, Linux native ELF only (no setuid/setgid; child no-new-privs), Windows direct .exe. No elevated launch. Linux pins executable FD for fexecve; path checks are not a complete security boundary against malicious concurrent directory changes or unsafe trusted programs. 1–5 rounds, 0.1–60s runtime timeout, 0.04–1s sampling, requested runtime budget ≤300s, creation/cleanup overhead separate. Alternating order; timeout/cancel only owned direct child, descendants may continue. If direct child termination unconfirmed, stop launching new apps.

Process creation latency is creation-call/exec-handshake time, not GUI readiness. Runtime to observed exit/timeout/cancel. RSS and CPU are sampled direct child only; short jobs may have null metrics, CPU lower bound before exit, CPU percent 100% whole machine. Completed-runtime delta only if all paired runs succeed; sampled deltas require balanced outcomes and samples. No universal conclusions. Reports include executable basenames, not arguments or full paths. Explicit new-file export. Linux GCC and harmless own-child synthetic checks verified; Windows x64 cross-link verified with Zig c++, real Windows child/UI/runtime not tested. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](UpdateLens-0.2.0-native-source.zip)

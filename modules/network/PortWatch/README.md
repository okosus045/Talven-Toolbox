# PortWatch 0.2.0 — native C++17

[Русский](README.ru.md)

Free, local, read-only view of **explicitly selected local ports**. Shows TCP listeners and UDP bound socket observations, local address scope and process owner clues where permitted. No connections, bind probes, DNS, network scans, killing, firewall changes or forwarding.

## Build & run

C++17, CMake 3.16+, platform SDK. No Python or psutil runtime; the optional integration-test script uses Python.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
# Linux direct build:
g++ -std=c++17 -O2 -pthread src/main.cpp -o portwatch
./portwatch inspect --ports 80,443,8080 --protocol both
./portwatch watch --ports 8080-8082 --protocol tcp --seconds 10 --interval 2
./portwatch inspect --ports 8080 --protocol tcp --redacted --output report.json
python tests/check_cli.py ./portwatch
```

On Windows use compiled `PortWatchDesktop.exe` (native Win32 GUI, no .cmd) or `portwatch.exe gui`; the console CLI remains available. GUI has selected ports/ranges and protocol, Inspect, Watch (2-second interval for at most 60 seconds), Stop, redaction switch (on by default), and new-only JSON. CLI allows 1–3600 seconds and 1–60 second interval. Linux is CLI-only; prior Tk/psutil and other OS backends are not in this port. Current native UI English; documentation bilingual.

## Evidence

- Native Linux x86(/64) proc IPv4/IPv6 TCP/UDP tables: filter by local port and TCP LISTEN state, ignore remote endpoint token contents, no connection or socket binding. UDP observations only indicate bound local sockets. To find selected inode owner clues, bounded local /proc PID/fd traversal checks socket link targets and reads only matching PID comm labels, not command lines or executable paths. Other fd link targets can be seen transiently while checking for socket references but never retained/reported. No process operation or signals (except own Ctrl+C handling).
- Native Windows IP Helper `GetExtendedTcpTable` listener owner PID and `GetExtendedUdpTable`, IPv4/IPv6. OS returns records internally; filter immediately to selected local ports. For selected PID, limited query access only, basename from image path kept, full path discarded. No elevation.
- 128 unique selected ports, 50,000 examined rows per protocol, 10,000 retained matching rows overall, bounded Windows table size 16 MiB, 4096 PID/50,000 fd owner walk limits (Windows owner cache 1024). Stop checks between records and directory entries, owned OS query may finish first. Coverage per protocol/family and owner uncertainty are exposed. Process exit/reuse and multiple holders can invalidate owner clues.
- Every selected port/protocol: observed, not observed, or unavailable/partial. OS may silently omit data even on successful read. Wildcard does not prove external exposure, and empty results do not prove availability. No conclusions about NAT/firewall/permission to bind/IPv6 dual stack or actual reachability.
- Local reports include selected port/protocol, local IP, scope, PID and basename if permitted; `--redacted` removes local IP/PID/name, retains generic status and scope. No remote endpoint content, executable paths, commands or packet data exported. Review metadata before sharing. Explicit new-only export never overwrites an existing file; watch exports last completed snapshot.

CLI exit 0 at least one family table read completely; 1 no complete family, 2 invalid input/I/O, 130 interrupted.

## Verification

Linux g++ compiled, 16 native assertions and CLI validation/redaction/new-only export checks passed. Actual local-only selected TCP 54321 capture returned both family query statuses complete in the cloud (no port probe/bind). Zig 0.17.1 cross-compiled x86_64 Windows GUI and CLI PE executables; GUI subsystem verified. No Wine/Windows runtime, so actual Windows tables and visual operation remain unverified. No user machine/network accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PortWatch-0.2.0-native-source.zip)

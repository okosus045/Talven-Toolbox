# RouteView 0.2.0 — native C++17

[Русский](README.ru.md)

Local route-table snapshots and comparison. IPv4/IPv6 prefixes, default routes, next hops, interfaces, metrics. No remote contacts, traceroute, probes, credentials or network configuration changes.

## Build and run

C++17, CMake 3.16+, platform SDK. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o routeview
./routeview snapshot
./routeview snapshot --include-identifiers --export before.json
./routeview snapshot --include-identifiers --export after.json
./routeview compare before.json after.json --export changes.json
python tests/check_cli.py ./routeview
```

Windows: compiled RouteViewDesktop.exe (Win32 without .cmd) or routeview.exe gui. Capture, Set baseline, capture again, Compare; or load private raw baseline/current snapshots. Default-only filtering, local reveal, Stop and new-only JSON. Redacted view/export by default; raw export separately selected and confirmed. Linux CLI-only, previous Tk/PowerShell/ip command implementation not carried forward. Native UI currently English, docs bilingual.

## Evidence and privacy

- Linux: local NETLINK_ROUTE RTM_GETROUTE dump only, IPv4/IPv6, no route creation/deletion, no external traffic. Destination, gateway, numeric interface index, metric, table/type and multipath weights when represented. Per-family 3-second deadline, 8 MiB data cap, 5,000 total route rows. Some source-specific routes are omitted and mark partial; unresolved nexthop objects/policies are not resolved. If no usable netlink rows/coverage, bounded proc IPv4/IPv6 fallback is explicitly partial (not all routing tables).
- Windows: native IP Helper GetIpForwardTable2, ConvertInterfaceLuidToAlias, GetIpInterfaceEntry to observe interface metrics where exposed. Active local forwarding table coverage, no adapter or route changes. Windows OS query may finish after Stop; cancellation prevents further processing.
- Complete means supported table reads succeeded without known truncation/parse failure, not all policy rules, compartments, VPN routes or actual path selection. Unknown next hop/metric not assumed zero. Metric alone cannot determine route selection. No causal diagnosis from row differences.
- Comparison uses exact normalized multiset rows, added/removed including multiplicity. A metric/next-hop change appears as removal and addition. Different backend/coverage or incomplete status marked non-comparable for confident interpretation.
- JSON schema 2 default uses report-local opaque prefix/gateway/interface/table/type aliases. Family, prefix length, numeric metrics, timestamp/coverage retained. Alias consistency within a comparison, not across separately redacted reports. Raw snapshots explicitly opt-in to allow offline comparison. Exports are new-only (POSIX mode 0600). Review network metadata before sharing; raw snapshots contain private local addresses. Old Python snapshot format is not directly loaded.
- Format: ordered top-level schema/identifiers/backend/status/captured/coverage/routes, arrays per route: family,prefix,destination,gateway,interface,route metric,interface metric,table,type,weight (strings; empty = unknown). Compare accepts own raw schema 2 single snapshots, not comparison/alias reports. Imported snapshots are unsigned records, not independently verified captures. Use ordinary stable files you control; file bounds/link checks are not a system sandbox against concurrent replacement.

CLI exit 0 complete snapshot/comparable comparison, 1 incomplete/unavailable/non-comparable, 2 invalid input/I/O.

## Verification

Linux g++ compiled; 16 native assertions (including synthetic netlink message, IPv4/v6 proc, redaction, comparison) and CLI fixture comparison/new-only export checks passed. Live local cloud netlink query unavailable, returned partial IPv4/IPv6 proc fallback. Zig 0.17.1 cross-compiled Windows x64 CLI and GUI PE; GUI subsystem verified. Actual Windows/Wine and visual execution unverified; no user network/PC touched.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](RouteView-0.2.0-native-source.zip)

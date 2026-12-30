# ServerPassport 0.2.0 — native C++17

[Русский](README.ru.md)

Capture explicit public endpoint evidence before/after migration: DNS, verified HTTPS status/certificate fingerprint/expiry when available, observed unauthenticated SSH host keys. No login, credentials, trust acceptance, restart, server/DNS/config changes or background monitoring.

## Build and run

C++17, CMake 3.16+, platform SDK. Linux TLS uses libcurl/OpenSSL. Windows full TLS build requires trusted libcurl/OpenSSL packages with CMake toolchain; the tested Zig Windows cross build lacks these dependencies and explicitly **does not probe HTTPS** (DNS and SSH observation remain available). Build Windows no-TLS variant with -DPASSPORT_ENABLE_TLS=OFF. Never fall back to unpinned WinHTTP/HTTPS. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread -DWITH_TLS src/main.cpp $(pkg-config --cflags --libs libcurl openssl) -o serverpassport
./serverpassport compare examples/before.synthetic.json examples/after.synthetic.json --json
python tests/check_cli.py ./serverpassport
```

The example snapshots are artificial offline records, not evidence about real domains. For your own **authorized public endpoints only**, specify stable aliases and explicit service ports:

```sh
serverpassport capture --dns site=your-domain.example --https web=your-domain.example:443 --ssh node=your-domain.example:22 -o before.json
serverpassport capture --dns site=your-domain.example --https web=your-domain.example:443 --ssh node=your-domain.example:22 -o after.json
serverpassport compare before.json after.json --export changes.json
```

Windows: compiled ServerPassportDesktop.exe (Win32 without .cmd), or serverpassport.exe gui. Enter one protocol alias=host[:port] per line, Capture with explicit confirmation, Cancel, Set baseline, load baseline/current, Compare, local private reveal, save redacted or explicit private snapshot. Linux CLI-only; previous Tk UI not carried forward. English UI/CLI, bilingual documentation.

## Safety and evidence

- ASCII DNS name with dotted labels or canonical public IP literal only; IPv6 service literals use brackets. Maximum 12 unique aliases, 1–15 seconds per stage. Reject private, loopback, link-local, multicast, reserved, mapped/tunneled and conservative special-use ranges. DNS system resolver may use normal local resolver; only vetted global addresses from its result are eligible for service probes. Up to 32 retained public addresses; one sorted observed address sampled. DNS waits are bounded; one resolver worker may finish after timeout, another DNS query reports busy rather than create unlimited threads.
- Linux HTTPS (and Windows full TLS optional build): direct TCP via libcurl pinned to the vetted address using CURLOPT_RESOLVE for hostnames or canonical literal, no proxy/netrc, no redirect, certificate and hostname verification required. Critical option setup must succeed before contact; verify observed primary IP matches selected. HEAD / HTTP/1.x, bounded 64 KiB header callback and timeout; SHA256 of verified DER via libcurl cert info/OpenSSL and cert expiry when available. If TLS backend unavailable, HTTPS is explicitly not probed. HTTP 503 is a verified response, not health proof.
- SSH uses trusted system OpenSSH ssh-keyscan, fixed RSA/ECDSA/Ed25519 types, selected canonical public numeric address and explicit port, timeout, capped output, no username/password/login/known_hosts change or trust-store updates. Fingerprint computed from structurally parsed public key, matched expected host token, SHA256. Linux bounded child; Windows fixed SystemDirectory/OpenSSH path. If missing/unavailable, say so. A changed key means **stop and verify independently with trusted provider/console**, never approve solely on this observation. Not identity proof.
- Comparison relies on matching aliases/protocols in two private snapshots. IP set/sample change, observed cert/expiry/status/key set changes and visibility changes only. Two failed captures cannot establish cause; load balancer nodes may differ. Imported unsigned schema-2 records are not independently reverified, no network on comparison; old Python format not directly loaded.
- Public JSON always redacted (no aliases, hostnames, raw IP/fingerprints). Local --show-private affects text only. Capture -o explicitly saves full private own-format snapshot; compare --export creates redacted change report. New-only files (POSIX 0600); private snapshots contain sensitive endpoint evidence; protect against tampering. Review metadata before sharing; no telemetry/upload. Use ordinary stable files you control; link/size checks do not form a concurrent-race security sandbox.
- Cancel prevents new stages and terminates owned keyscan child; resolver may finish independently and bounded TLS/system calls may finish later. Endpoint receives normal DNS/TLS/SSH request metadata. No arbitrary port scans/private target contacts, no settings changes.

CLI exit 0 observation/comparison finished (not health), 2 invalid input/I/O, 130 interrupt.

## Verification

Linux g++/libcurl/OpenSSL compiled; 34 native assertions including public/private/reserved filtering, endpoint validation, SHA256/key blob parsing, offline comparison, redaction and cancellation; CLI synthetic comparison/refused-private/new-only checks passed. No live external contact, TLS/SSH live runtime not verified. Zig 0.17.1 cross-compiled Windows x64 CLI/GUI PE **no TLS build**, GUI subsystem verified. Actual Windows/Wine/DNS/SSH and visual GUI unverified. No user PC/network accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ServerPassport-0.2.0-native-source.zip)

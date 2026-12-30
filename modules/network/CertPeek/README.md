# CertPeek 0.2.0 — native C++17

[Русский](README.ru.md)

Local metadata viewer for one public X.509 certificate in PEM or DER. SHA-256 fingerprint, UTC dates, public key type/size, expiry relative to a chosen date. No private-key loader, chain verification, certificate import, network connections or remote lookup.

## Build/run

C++17, CMake 3.16+, platform SDK. Linux uses OpenSSL libcrypto X.509 parser; Windows native Crypt32 certificate parser, no OpenSSL dependency. No Python runtime (optional integration test uses Python).

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 src/main.cpp -lcrypto -o certpeek
./certpeek --file examples/synthetic.pem --date 2025-02-01 --json
./certpeek --file examples/synthetic.der --date 2025-12-31 --json --reveal
python tests/check_cli.py ./certpeek
```

Windows: compiled CertPeekDesktop.exe (native Win32, no .cmd) or certpeek.exe --gui. Open one selected certificate, enter YYYY-MM-DD and Check date. Local Reveal names, Copy redacted and new JSON export. Linux CLI-only; previous Tk UI not carried forward. UI English, documentation bilingual.

## Evidence & privacy

- Input cap 512 KiB, ordinary selected file; links/reparse/ancestors rejected, descriptor identity/size/version checked. Exactly one PEM CERTIFICATE block or definite-length DER certificate, no trailing DER data, no bundle or private-key block. Selected bytes read briefly to recognize/reject format; select the public certificate, not a private key. No private-key contents or raw certificate bytes emitted. Not a secure erasure tool. Use stable files you control; checks are not a system sandbox against concurrent replacement.
- CLI without date uses current UTC instant; GUI/override checks midnight UTC on Gregorian date. Not-yet-valid before not-before, expired only after not-after; within 30 days flagged near expiry; remaining days mathematically floored duration, not calendar date count. Invalid intervals/dates refused.
- SHA-256 over DER, public RSA/DSA/EC size where platform provides, Ed25519/Ed448 encoded public-key bits 256/456 (not security strength). Unknown key sizes null. Supported SAN disclosure: DNS, email, URI, IP; other SAN types not displayed in native port. Subject/issuer from local parser.
- Names hidden by default. Explicit CLI --reveal includes subject/issuer/SAN in local text/JSON stdout; new output-file export and GUI copy/save always redacted. Report omits filename/path; fingerprint uniquely identifies cert and dates/algorithm may reveal context. Review before sharing. Explicit new-only file (POSIX mode 0600), no overwrite/telemetry.
- Dates and fingerprints are not trust evidence: no signature, chain, revocation, hostname matching, online retrieval or enrollment. Synthetic fixture is ASN.1 certificate-shaped public data with dummy signature and synthetic modulus, NOT a valid trusted certificate; no private key generated/used.

CLI exit 0 parsed metadata (not trust), 2 invalid input/certificate/GUI unavailable.

## Verification

Linux g++ compiled, 18 native checks (UTC date/leap/boundary, strict DER/PEM/bundle input, redaction) and synthetic public PEM/DER CLI fingerprint/date/key/RSA2048/reveal/new-only export checks passed. No private keys generated/loaded; invalid private-key marker test contains only dummy text. Zig 0.17.1 cross-compiled Windows x64 CLI+GUI PE, GUI subsystem verified. Windows/Wine and actual visual runtime unverified. No user files/network accessed.

MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](CertPeek-0.2.0-native-source.zip)

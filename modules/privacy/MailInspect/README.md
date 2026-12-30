# MailInspect 0.2 (Rust)
[Русский](README.ru.md)

Inspect explicitly selected saved local .eml. Native egui GUI with timeout/cancel and separate filename-reveal consent, MIME parts/claims/observations/header counts; JSON export. No HTML rendering, opening links or attachments, extracting or decoding attachment bodies, mail account access or sending messages.

    cargo run --release -- --gui
    cargo run --no-default-features -- message.eml
    cargo run --no-default-features -- message.eml --json --output audit.json
    cargo run --no-default-features -- message.eml --timeout 45
    cargo run --no-default-features -- message.eml --include-filenames --output named.json
    cargo test --no-default-features

Parent launches its own local parser worker with 1–60 second wall timeout, cancellation, stdout 4 MiB cap, stderr discarded; on cancellation/overflow/timeout kills/reaps only own worker. Optional Unix address-space/CPU limits, not Windows memory guarantee. Worker bounded pure MIME parser: 16 MiB input, 2000 parts/depth 40, 3000 headers per part, 2 MiB header region, 64 KiB relevant header values, 200 auth claims, bounded work/time. No attachment-body decode, content sniffing or execution. Handles ordinary multipart boundary lines, unencoded embedded EML, selected MIME params and common RFC2231/RFC2047 filename metadata. Encoded embedded messages left unchecked and annotated partial. Uncommon/malformed MIME syntax may differ from Python email parser; not forensic verifier or sandbox.

Report: known top-level header-name counts only; unknown-header count and duplicates; safe allowlisted MIME labels or major/other, disposition, encoding, attachment count, approximate encoded length, base64 decoded-size estimate from alphabet/length/padding only. Filename indicators known extension/other, executable-like suffix, double extension, path/traversal, declared type discrepancy. Not a malware/phishing/reputation verdict. HTML presence only. Recognized Authentication-Results/ARC/Received-SPF method/result labels are **UNVERIFIED CLAIMS**, no DNS, DKIM/SPF/DMARC verification or proof of authenticity.

Default excludes filenames, raw header values, mail addresses, subject, body, paths, attachments, message ID, domains, custom MIME subtype text. Explicit name reveal in CLI or GUI can expose private names locally and in report; review all metadata before sharing. Only selected stable EML read, direct links/reparse/UNC refused, metadata stability checks cannot prove concurrent same-size/mtime consistency. New-only reports; failed new write may remain partial rather than deleting path. CLI exit 0 completed without risk or partial, 1 input/worker failure, 2 incomplete/risk. No network or clipboard monitoring. Windows/visual GUI verification separate. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](MailInspect-0.2.0-native-source.zip)

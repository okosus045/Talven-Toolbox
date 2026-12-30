# ChecklistProof 0.2.0 — Rust native port
[Русский](README.ru.md)

Compare a selected local folder to a user-provided delivery checklist (relative filenames, optional SHA-256, separate manual attestations). No input modification, deletion, network, or file execution.

## Run
Rust stable + Cargo. Native egui window (system file chooser); no Python.
```sh
cargo run -- --gui
cargo run --no-default-features -- --checklist requirements.json --folder delivery
cargo run --no-default-features -- --checklist requirements.json --folder delivery --check-manual 1 --report report.new.json --save-checklist requirements.new.json
cargo test --no-default-features
```
Default build includes GUI; `--no-default-features` enables CLI-only core tests. First Cargo build downloads dependencies; runtime is offline.
```json
{"version":1,"files":[{"path":"README.md"},{"path":"docs/empty.txt","sha256":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}],"manual":[{"text":"Review instructions","checked":false}]}
```
GUI: open checklist, choose folder, verify in background, view file evidence or manual attestations, mark checkboxes, explicitly save report/checklist as new files. CLI returns 0 when audit executes, 2 on errors (not a pass/fail score).
Evidence: present-unverified (existence only), hash-match/mismatch, missing, extra, unknown. Manual checkboxes are not automatic verification.

Limits: JSON 1 MiB, 3,000 expected files/manual items, inventory 20,000 entries/depth 64, SHA-256 256 MiB/file and 1 GiB approximate budget. Relative names exact, no traversal, Windows device names/alternate streams, casefold/NFC collisions, symlinks/reparse points rejected. Unseen entries in incomplete scans report unknown. Directory metadata rechecked; concurrent changes may escape detection. Not an adversarial filesystem sandbox or atomic snapshot. Output includes relative names and manual text, not file contents or absolute selected folder path; review before sharing. Only new output files, no overwrite. A failed write may leave partial output.

MIT. Linux core/CLI tests are synthetic; Windows/macOS actual filesystem and native window visuals require separate validation.

Verified Linux: 22/22 synthetic core and CLI integration tests passed with `cargo test --no-default-features --locked`.

Default GUI feature also passed Linux `cargo check`; actual window rendering/interaction not tested in a live desktop session.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ChecklistProof-0.2.0-native-source.zip)

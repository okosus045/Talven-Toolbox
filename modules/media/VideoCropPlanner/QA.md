# Verification — Rust 0.2.0

- Actual CLI-only locked tests: 9/9 passed; includes 1,000 deterministic crop/letterbox rectangle cases, real CLI export and no-overwrite check.
- Actual original Python CLI versus Rust CLI JSON: 20/20 exact cases with randomized sizes and focal points.
- Default-feature locked cargo check and cargo build passed. Linked binary reports 0.2.0 and computed the expected 1920×1080 to portrait plan.
- Actual GUI entrypoint clean exit 2 because no DISPLAY or Wayland socket exists. No visual or Windows runtime verification claimed.
- Synthetic inputs only; no source media modified, no network or publication.

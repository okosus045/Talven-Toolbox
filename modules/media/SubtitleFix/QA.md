# Verification
- Stable Rust/Linux x86_64. Locked dependencies.
- 28/28 integration tests pass: SRT/WebVTT timing syntax and bounds, headers/metadata/payload preservation, UTF-8/UTF-16 BOM, malformed cue failures, exact rational half-away rounding, shift/stretch/inline timestamp checks, timing-only preview, advisory overlap and reading speed, exclusive matching-format export, real CLI apply refusal and success.
- 18 actual old/new CLI differential comparisons on entirely synthetic subtitles matched stdout/exit status and bytes of successful export.
- Default eframe GUI `cargo check --locked` and `cargo build --locked` passed. Actual linked binary --version and 500 ms preview pass.
- GUI entrypoint launched and exits cleanly code 2 because cloud DISPLAY/Wayland unset. No visual or Windows runtime verification. Original Python unchanged; no protected or personal media used.

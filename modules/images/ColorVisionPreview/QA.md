# QA — v0.1.0

Verified on Linux, Python 3.12.16, Pillow 13.0.0 and optional NumPy installed:

- 12/12 unittest checks passed, including standard sRGB transfer and 8-bit round-trip, endpoint primary-color values, identity and linear interpolation, neutral preservation, scalar exact reference against individual pixels, optional NumPy agreement (maximum 1 code value on seeded test image), no source mutation, visible transparency flattening and metadata removal, existing-path refusal, dimension/input limits, animation rejection, cancellation and real CLI.
- All three modes exported separate full-size 960×520 RGB PNGs from the included artificial design palette. No real personal image used, no network services.
- Endpoint matrices cross-checked against the published colorspace endpoint table and Machado et al. paper citation. Intermediate simulation amount is explicitly a linear blend to the endpoint, not the complete Machado severity model or a medical test. No medical accuracy claimed.
- Pure-Python wheel built and installed in isolated temporary target; installed CLI created a full-size approximate simulation PNG.
- Native Tk GUI includes original + current mode panes, mode selector, amount slider, debounced preview worker, cancellable full-size export, and clear approximation label. Source compile check passed. Headless cloud display unavailable: **live GUI interaction and actual Windows runtime not yet tested**. No standalone EXE claim; `.pyw` opens via an installed Python.

Manual desktop acceptance:

1. Open `examples/palette.png`. Switch modes and move amount slider to 0%; both panes should display identical visible colors. At 100%, mode changes should alter saturated swatches.
2. Rapidly adjust the slider and switch mode. Wait for the final preview; it must correspond to the displayed mode/amount. Resize window and verify both panes fit the same scale.
3. Export simulation to a new PNG; verify orientation/dimensions, no source metadata, original checksum unchanged. Try reusing original or output path: must fail without overwriting.
4. Begin large export and cancel, then close during processing; no source mutation, no persistent history. PNG writing may finish if already started.

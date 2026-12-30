# QA — v0.1.0

Verified on Linux, Python 3.12.16 and Pillow 13.0.0:

- 12/12 unittest checks passed, including exact identical images, per-channel threshold boundaries, threshold 255, adjacent tile components, random mask count cross-check, explicit resized-image mode, transparent visible pixel equality, metadata removal, exclusive report/heatmap creation and original image hashes preserved, invalid args/cancellation, real CLI and included demo comparison.
- Included synthetic fixture pair: 4,741 / 547,200 pixels changed (0.8664%), two regions, max channel difference 182, strict alignment. Full PNG heatmap and JSON report were produced and read back.
- Pure-Python wheel built and installed in isolated temporary target; installed CLI created JSON report and PNG heatmap for demo with identical counts.
- GUI source compiles. Native Tk desktop with side-by-side/heatmap modes, threshold and tile controls, explicit approximate resize, region focus, cancellation and exports. Actual display interaction/Windows runtime not tested on headless cloud; no standalone EXE claim. `.pyw` opens via an installed Python.
- No real personal screenshots or network services used.

Manual desktop acceptance:

1. Open synthetic `before.png` and `after.png`; compare and verify two regions and changed percentage. Click each region, toggle focus, switch view layouts, resize window.
2. Set threshold to 255 and compare; zero changed pixels. Restore threshold 0 and rerun.
3. Open images of different sizes. Strict mode must refuse; explicitly enable resize and verify approximate warning/label.
4. Export PNG and JSON to new files, then attempt same paths or input paths and verify no overwrite.
5. Initiate a large comparison, cancel and confirm UI resumes with previous result preserved.

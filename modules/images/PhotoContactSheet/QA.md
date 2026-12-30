# QA — v0.1.0

Verified on Linux, Python 3.12.16 and Pillow 13.0.0:

- 13/13 unittest checks passed, including exact margins/gaps, fit vs cover pixels, explicit ordering and pagination, labels off default/opt-in, scaled preview, folder ordering and recursive opt-in, normalized path deduplication, symlink skipping, placeholder confirmation, RGB metadata-free new output and unchanged source checksum, bounds/invalid layouts, cancellation and actual CLI page export.
- Synthetic examples: six geometric photos in varied aspect ratios. Ran genuine CLI exports using A4 portrait (2480×3508): page 1/2 contained four images in fit mode, page 2/2 two images in cover mode with optional labels. No placeholders, no real or third-party photos, no network services.
- Pure-Python wheel built and installed in isolated temporary target; installed CLI created page 2/2 in full resolution.
- Native Tk GUI includes explicit file/folder selection with optional subfolders, ordering controls, paper presets and custom px values, rows/cols/margin/gap, fit/cover, basenames off by default, page navigation, cancellable preview and new-only PNG export with placeholder confirmation. Source compile check passed. Headless cloud display unavailable: **live GUI interaction and actual Windows runtime not yet tested**. No standalone EXE claim; `.pyw` opens via an installed Python.

Manual desktop acceptance:

1. Add six example images, reorder two, choose two rows/two columns. Verify page 1/2 and page 2/2 correspond to list order.
2. Compare fit vs cover and toggle labels. Confirm source files untouched and names only shown when clicked. Resize window and check page preview fits.
3. Export both pages to different new PNG paths; verify full resolution, missing original metadata, and refusal to overwrite either existing output or source file.
4. Add a deliberately malformed synthetic file and render preview. Confirm placeholder and explicit export confirmation; declining should write no file. Cancel a large preview/export and confirm the worker stops after bounded current operation.

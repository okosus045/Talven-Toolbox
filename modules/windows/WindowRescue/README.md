# WindowRescue — native C++17 port
[Русский](README.ru.md)

Read-only Windows monitor/workarea and top-level visible-window geometry. Detect off-screen and clipped rectangles and preview fit to an appropriate monitor. Never moves or resizes other windows, reads window titles/text, captures screenshots, queries executable paths/command lines, or changes settings. The only process identifier is PID.

Linux build: `g++ -std=c++17 -O2 src/main.cpp -o WindowRescue`
CMake: `cmake -S . -B build && cmake --build build --config Release`
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib dwmapi.lib comdlg32.lib /Fe:WindowRescue.exe`

- `WindowRescue --gui` native Win32 interface with manual scan, synthetic demo, selection, GDI display/workarea/current/fit rectangle drawing, and new-file JSON export.
- `WindowRescue scan --export new.json` Windows only.
- `WindowRescue demo` synthetic on any platform.
- `WindowRescue manual --display 0 0 1920 1080 --workarea 0 0 1920 1040 --window -500 30 500 800` synthetic/manual; repeat rectangle flags for multiple monitors/windows.
- `WindowRescue --self-test` synthetic geometry tests.

The collector uses documented EnumDisplayMonitors/GetMonitorInfoW, EnumWindows/IsWindowVisible/IsIconic/GetWindowRect/GetWindowThreadProcessId and DwmGetWindowAttribute for known cloaked windows. No window handles exported. Coordinate context and DPI virtualization/invisible borders/display changes may make observations approximate. Minimized/known cloaked windows omitted; shell/auxiliary windows can appear. Geometry is not real screen visibility or occlusion. Limits 64 monitors and 1024 qualifying windows. Duplicate PIDs possible.

Exact rectangle-union area (overlap never double-counted); proposed placement chooses largest workarea overlap then nearest workarea, and clamps/resizes a **preview rectangle only**. Fully workarea-covered multi-monitor windows receive no suggestion. No action applies suggestions. Reports contain PIDs and geometry; review before sharing. New-file export only; no destructive cleanup. Linux g++ and 17 synthetic geometry/privacy checks plus manual CLI verified. Windows x86-64 PE cross-link verified with Zig c++; actual Windows GUI behavior and Win32 collector runtime not verified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](WindowRescue-0.2.0-native-source.zip)

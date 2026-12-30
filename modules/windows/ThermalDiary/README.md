# ThermalDiary — native C++17
[Русский](README.ru.md)

Offline review of **your selected temperature sensor CSV log** in a native Win32/GDI dashboard or CLI. No hardware access, live monitoring, stress test, configuration changes or network.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o ThermalDiary`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:ThermalDiary.exe`.

- `ThermalDiary gui`: select CSV, date order (before opening), temperature columns, threshold, max gap, unit, analyze/cancel/selected sensor chart/redacted JSON.
- `ThermalDiary list sample.csv --date-order dmy`
- `ThermalDiary analyze sample.csv --columns 1 3 --threshold 80 --max-gap 10 --date-order dmy --export review.json`
- `ThermalDiary --self-test`

Column numbers one-based excluding timestamp fields; choose actual temperature columns. Input C or F, threshold always Celsius. UTF-8/UTF-8 BOM, BOM UTF-16, CP1252 fallback, comma/semicolon/tab, quotes, combined timestamp or Date/Time fields, LHM sensor ID/name double header. Auto supports ISO/year-first and day-first dotted dates; slash dates DMY/MDY explicit, with dotted ordering controlled too. ISO numerical offsets supported; no timezone guessed; mixed offsets/naive or duplicate/reversed times rejected. Locale variants may need conversion.

Peak and nearest-rank P95 sample-based. Seconds above threshold estimated from earlier sample only when both adjacent samples valid and gap ≤ specified bound; missing/long-gap time unknown, no extrapolation. Min/max bins (120) chart, not continuous reconstruction. Invalid/out-of-range temperatures excluded. Bounded 32 MiB/200k rows/256 cols/4M cells; max32 selected columns, field limits/cancel. Redacted JSON omits labels, file paths and absolute timestamps; select list local only. Export new file, source untouched. Real HWiNFO/LHM logs/Windows GUI untested; Linux synthetic locale/time/gap/P95/CLI checks and Windows x64 cross-link verified. No hardware safety diagnosis. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](ThermalDiary-0.2.0-native-source.zip)

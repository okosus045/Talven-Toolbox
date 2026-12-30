# ProcessMap — нативный порт C++17
[English](README.md)

Дерево локальных процессов только для чтения, индивидуальный RSS и процент CPU, связи родителей с проверками повторного PID и циклов. Не управляет процессами, не читает командные строки, пользователей, окружение, полные пути и скриншоты. Windows: Toolhelp, чтение счётчиков времени/памяти; Linux: /proc/PID/stat. Имена процессов не являются доказательством доверия.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o ProcessMap`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
Windows MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp psapi.lib comdlg32.lib user32.lib gdi32.lib /Fe:ProcessMap.exe`.

- `ProcessMap --gui`: нативное окно Windows, выборка/отмена, поиск, экспорт.
- `ProcessMap --interval .5 --search explorer`: локальное дерево с родителями.
- `ProcessMap --json --output new.json`: обезличенные агрегаты в новый файл.
- `ProcessMap --self-test`: синтетические проверки.

CPU в процентах одного логического ядра; RSS не суммируется. Интервал 0.1–3 с, до 8 с/10 тыс. процессов на проход. Неизвестные значения отмечены; частичный отчёт — код 2. Экспорт без имён/PID, без перезаписи или удаления. Linux g++ и локальный агрегат проверены; Windows GUI и сборка не проверены. Поиск без регистра ASCII. Не заявляется идентичность внешнего вида или производительности Python-версии.

MIT.


Windows x64: кросс-сборка PE прошла в облаке с Zig 0.17.1. Запуск и интерфейс на реальной Windows ещё не проверены.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](ProcessMap-0.2.0-native-source.zip)

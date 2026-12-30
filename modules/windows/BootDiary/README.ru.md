# BootDiary — нативный C++17
[English](README.md)

Локальные данные о времени загрузки/выключения только для чтения. Windows Event Log API: только канал Microsoft-Windows-Diagnostics-Performance/Operational, указанный provider и события 100/200, только разрешённые поля времени, без произвольного XML, имени ПК/пользователя, SID, имён приложений или сырых логов. Linux только текущая загрузка: /proc/uptime и systemd-analyze time по фиксированному абсолютному пути, без оболочки, таймаут 12 с. Не меняет автозагрузку и питание.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o BootDiary`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp wevtapi.lib user32.lib gdi32.lib comdlg32.lib /Fe:BootDiary.exe`.

- `BootDiary gui`: окно Win32, чтение/отмена/базовый снимок/загрузка базового/сравнение/сохранение.
- `BootDiary snapshot --count 30 --output before.json`
- `BootDiary compare before.json after.json --output changes.json`
- `BootDiary --self-test`

1–50 событий Windows, бюджет 12 с, буфер выбранных полей ≤64 КиБ на событие. Linux загрузка оценивается по uptime и часу ОС; выключение неизвестно. Неизвестные значения не равны нулю. Последнее известное и медиана по записям; сравнение только разных идентифицируемых событий одной платформы с более поздним снимком. Оценки старта Linux в пределах 120 с считаются возможно одной загрузкой. Причинность не утверждается. UTC и проверенные поля длительности в отчётах; перед передачей проверьте. Импорт JSON schema-1 ≤4 МиБ, проверка источника/ID/платформы/времени/длительности. Экспорт нового файла. Linux GCC и синтетические проверки пройдены; Windows x64 PE кросс-сборка проверена через Zig c++, реальный Event Log/GUI Windows не проверены. MIT.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](BootDiary-0.2.0-native-source.zip)

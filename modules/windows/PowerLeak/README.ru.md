# PowerLeak — нативный C++17
[English](README.md)

Локальные снимки батареи и отдельные признаки сна ОС только для чтения. Windows GetSystemPowerStatus (процент/питание/наличие; ёмкости неизвестны без отдельного импорта), Linux power_supply sysfs с ограничениями. Сравнение снимков без утверждений о непрерывном сне или виновном процессе. Не меняет питание, сон, конфигурацию, не выполняет ремонт/нагрузку, не работает в фоне и не подключается к сети.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o PowerLeak`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:PowerLeak.exe`.

- `PowerLeak gui`: окно Win32, снимок/базовый/загрузка/сравнение, явный запрос признаков сна/отмена, импорт XML/локальный экспорт.
- `PowerLeak snapshot --output before.json`
- `PowerLeak compare before.json after.json --output change.json`
- `PowerLeak evidence --output clues.json`
- `PowerLeak import-report existing-batteryreport.xml --output capacity.json`
- `PowerLeak --self-test`

Поля энергии/заряда Linux только при наличии; агрегированный процент из полных совместимых данных. Локальные имена батарей не уникальные идентификаторы. Чистая потеря/прибавка за интервал настенных часов; пробуждение, использование или зарядка между точками неизвестны. Нет гарантий безопасности.
Windows только пять фиксированных read-only запросов powercfg (/lastwake, /requests, /waketimers, /availablesleepstates, /devicequery wake_armed) через доверенный System32. Linux читает sleep state/mem_sleep и считает совпадающие сообщения ядра о сне через фиксированный journalctl за 24 часа. До 12 с/64 КиБ на запрос, отменяется только собственный дочерний процесс. Сырые Windows-признаки могут содержать пути программ/имена устройств: только локально, проверьте перед передачей. Пустой результат/ошибка — неизвестно. Импорт существующего batteryreport XML ≤16 МиБ, UTF-8/UTF-16, ограниченная вложенность, DTD/entity объявления запрещены; только целые поля ёмкости/циклов, без имён/серийников. Проверка импортированных снимков, экспорт новым файлом без удаления. Linux синтетические endpoint/sysfs/XML/CLI проверены; Windows x64 кросс-сборка проверена Zig c++, реальное оборудование/powercfg/GUI не запускались. MIT.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](PowerLeak-0.2.0-native-source.zip)

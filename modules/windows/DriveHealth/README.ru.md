# DriveHealth — нативный C++17
[English](README.md)

Локальные данные ОС/контроллера о дисках только для чтения. Без нагрузок, self-test, записи на диск, ремонта, повышения прав и фонового мониторинга. Windows: Storage PhysicalDisk / StorageReliabilityCounter через фиксированный PowerShell из System32, доверенный системный модуль, без профиля, лимит JSON и 35 с. Linux: lsblk по фиксированному абсолютному пути и ограниченный fallback sysfs (whole-disk имена, возможны виртуальные устройства). Только явно запрошенный SMART на Linux: smartctl -n standby -H -A -j для проверенного блочного устройства; защита standby может не предотвратить пробуждение. Никаких self-test; до 5 с на запрос и 60 с на опциональный SMART. В тестах реальный SMART не запускался.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o DriveHealth`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp user32.lib gdi32.lib comdlg32.lib /Fe:DriveHealth.exe`.

- `DriveHealth gui`: нативное окно Win32, проверка/отмена/обезличенный экспорт.
- `DriveHealth inspect --output new.json`: локальная инвентаризация.
- `DriveHealth inspect --json`: обезличенные данные.
- `DriveHealth inspect --smart`: опциональный SMART Linux с возможным пробуждением диска.
- `DriveHealth --self-test`: синтетические JSON/SMART/sysfs/приватность.

Локальные метки Disk N; серийники, модели, имена, пути устройств/монтирования не экспортируются. Размер, тип, шина, здоровье, состояние, температура, износ, часы и ошибки — отдельные разрешённые поля; неизвестные не угадываются. Флаг rotational не доказывает SSD. Только температурные датчики drivetemp/nvme, не CPU/GPU. Износ — оценка использования, а не оставшийся срок. SMART биты 0–2 отмечают частичность; отсутствие данных не означает плохое/хорошее здоровье. До 32 записей, 2 МиБ вывода. Экспорт новым файлом без удаления. Linux GCC и синтетические тесты; Windows x86-64 PE кросс-сборка проверена через Zig c++, реальный Windows GUI/Storage и оборудование не проверялись. MIT.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](DriveHealth-0.2.0-native-source.zip)

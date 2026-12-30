# FileLockInspector — нативный C++17
[English](README.md)

Просмотр признаков использования явно выбранного файла только для чтения. Не завершает/перезапускает процессы, не читает содержимое файлов, память, командные строки и окружение. Windows Restart Manager только start/register/list/end; Toolhelp-имя и время создания проверяются для найденного PID, неизвестное имя не угадывается. Linux метаданные FD по точным device+inode и /proc/locks, только comm совпавших процессов.

Linux: `g++ -std=c++17 -O2 -pthread src/main.cpp -o FileLockInspector`.
CMake: `cmake -S . -B build && cmake --build build --config Release`.
MSVC: `cl /std:c++17 /EHsc /O2 /DUNICODE /D_UNICODE /DNOMINMAX src\main.cpp rstrtmgr.lib user32.lib gdi32.lib comdlg32.lib /Fe:FileLockInspector.exe`.

- `FileLockInspector --gui`: окно Win32, выбор/проверка/отмена/локальный экспорт.
- `FileLockInspector path/to/local.txt --json --seconds 5 --max-fds 100000`
- `FileLockInspector path/to/local.txt --output new.json`: явно выбранный новый файл.
- `FileLockInspector --self-test`: синтетические проверки таблицы блокировок.

Только обычные файлы, прямые UNC, ссылки/reparse points в пути и известные удалённые диски Windows отклоняются; сетевые монтирования могут не распознаться, выбирайте локальные. Linux до 4096 процессов, максимум 1 млн FD/60 с, обычно 100 тыс./5 с. Windows RM до 4096 записей и пяти повторов; синхронные запросы могут задерживать отмену. Наличие FD не доказывает эксклюзивную блокировку, отсутствие совпадений не доказывает свободу файла. Ограничения прав, гонки, mmap, пространства имён и другие механизмы могут быть невидимы. Идентичность файла проверяется в конце. Отчёт содержит путь и PID/имена совпадений, проверяйте перед передачей. Экспорт без перезаписи или удаления при сбое. Linux GCC и синтетические тесты проверены, Windows x86-64 PE кросс-сборка проверена через Zig c++; реальный GUI/RM не проверены. MIT.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](FileLockInspector-0.2.0-native-source.zip)

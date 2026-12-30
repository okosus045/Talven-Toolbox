# MediaDoctor 0.2.0 — нативный C++17

[English](README.md)

Локальные технические метаданные выбранного видео/аудио и необязательный проход пакетов через доверенный FFprobe. Без проигрывания, извлечения, конвертации, перекодирования, копирования содержимого и сетевых запросов.

## Сборка

C++17, CMake 3.16+, SDK системы, установленный доверенный FFprobe. Python для работы не нужен (необязательный тест использует Python). Автоматической загрузки/установки нет.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
g++ -std=c++17 -O2 -pthread src/main.cpp -o mediadoctor
./mediadoctor video.mp4
./mediadoctor video.mp4 --packet-check --timeout 60
./mediadoctor sound.wav --json --output media.report.json
python tests/check_cli.py ./mediadoctor
```

Linux — фиксированные доверенные /usr/bin/ffprobe или /usr/local/bin/ffprobe. Windows — ffprobe.exe из системного каталога, иначе явно выберите установленный доверенный инструмент абсолютным --ffprobe либо Select tool в GUI. Нет PATH/поиска из текущей/медиа-папки. Только точное имя ffprobe, обычный абсолютный локальный путь без ссылок, исключение текущей/медиа-папки по идентичности. Явно выбранному инструменту должны доверять вы.

Windows — собранный MediaDoctorDesktop.exe (Win32 без .cmd) или mediadoctor.exe gui. Файл/инструмент, необязательный packet check, таймаут, Inspect, Cancel, новый JSON. Linux — CLI; старый Tk не перенесён. Интерфейс пока английский, документация двуязычная.

## Источники и пределы

- Явно выбранный обычный локальный файл, ссылки/reparse/UNC отклонены, проверка предков/метаданных идентичности/размера/версии до и после. Linux x86_64 передаёт закреплённый /proc/self/fd/N (повторное открытие пути не меняет выбранный файл); Windows read-only handle метаданных запрещает write/delete sharing на время разбора. Стабильные доверенные пути: всё равно не системная песочница от гонок/любого поведения парсера.
- Разрешённые demuxer по расширению: MP4/MOV/M4A/M4V/3GP/3G2, MKV/WebM, AVI, WAV/FLAC/MP3/Ogg/Opus/AAC/AIFF, WMA/WMV, FLV, TS/M2TS. Нет playlist/произвольных demuxer/URL. Protocol whitelist file, format whitelist, MOV external references/absolute paths отключены. Запуск парсера напрямую без shell. Нет запуска проигрывателя, FFmpeg-конвертации и извлечения содержимого.
- FFprobe может использовать внутренние медиапарсеры. Таймаут 1–120 с, stdout до 2 МиБ/diagnostics до 256 КиБ, 128 streams, max allocation 64 МиБ на выделение, ограниченные probe/analyze опции. Stop завершает только свой FFprobe. Внешний парсер не является security sandbox: используйте актуальный доверенный FFmpeg, избегайте специально вредоносных файлов. Смонтированный диск может пользоваться сетью ОС.
- Только технические разрешённые поля flat FFprobe: контейнер, фактический размер, длительность/битрейт, stream index/type/codec/profile, размеры, pixel format, средний/заявленный FPS, color, rotation, sample rate/channels/layout, длительность/скорости/кадры/пакеты при наличии. Пропуски не ноль. Произвольные tags/title/comments, имена/пути и raw stderr исключены.
- Packet walk просит FFprobe считать пакеты, без намеренного воспроизведения/декодирования/извлечения/кодирования. Необычные codec/pixel, HDR, rotation, multichannel, неизвестные поля и диагностика — повод проверить, не гарантия совместимости/целостности/безопасности. Успех не доказывает синхронизацию/воспроизводимость.
- Явный новый отчёт (POSIX 0600), без перезаписи/телеметрии/отправки. Проверьте метаданные перед передачей; исходное медиа не изменяется.

CLI: 0 разобрано без риска/диагностики (не доказательство целостности), 1 неверный ввод/таймаут/ошибка инструмента, 2 риск/диагностика, 130 отмена.

## Проверки

Linux g++: 12 нативных проверок (flat allowlist, FPS/числа, приватность, HDR/rotation/diagnostics, отмена/лимит) и реальный доверенный FFprobe 7.1.6 на синтетическом 0,1 с полностью тихом WAV, packet walk, неверный файл/playlist/relative tool отклонены, новый экспорт. Не было проигрывания или пользовательского медиа. Zig 0.17.1 собрал Windows x64 CLI/GUI PE, GUI subsystem проверен. Windows/Wine, реальный Windows FFprobe и визуальное выполнение не проверены.

MIT.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](MediaDoctor-0.2.0-native-source.zip)

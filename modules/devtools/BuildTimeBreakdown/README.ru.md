# BuildTimeBreakdown 0.1.0

Выбранный локальный CSV с колонками stage,seconds, необязательный заголовок; только общие ASCII-названия этапов (не пути). Суммирует одинаковые этапы и сортирует. Без кавычек, запуска сборки и вывода о настенном времени. До 1 МиБ, 10 000 строк; не используйте изменяемый файл. Ссылки/reparse проверяются по метаданным.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI example: `BuildTimeBreakdown "/tmp/build-timings.csv"`

Absolute file path; fixture content: stage,seconds then compile,2.5 and link,1 on separate lines.

`--help` lists arguments, `--self-test` tests core, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверен. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

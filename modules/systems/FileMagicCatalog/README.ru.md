# FileMagicCatalog 0.1.0

Читает не более 64 начальных байт явно выбранного стабильного локального файла, подсказки PNG/JPEG/GIF/ZIP/PDF/ELF/MZ/GZIP/RIFF WAVE/WebP/SQLite. Не выводит исходные байты или путь. Ссылки/reparse отклоняются; без разбора содержимого, запуска, проверки формата или вердикта безопасности.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `FileMagicCatalog /tmp/sample.magic`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

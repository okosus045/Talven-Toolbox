# ElfHeaderInspect 0.1.0

Чтение ELF32/ELF64: порядок байтов, тип, архитектура, границы таблиц программ и секций, расширенные счётчики. До 16 МиБ. Без запуска или гарантий пригодности. Используйте стабильный локальный файл; ссылки/reparse отклоняются.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `ElfHeaderInspect /tmp/sample.elf`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

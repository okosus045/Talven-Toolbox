# PESectionInspect 0.1.0

Чтение метаданных PE32/PE32+: архитектура, RVA входа, секции и интервалы. Отмечает пересечения и выход за границы. До 16 МиБ, 96 секций. Ссылки/reparse отклоняются; выбирайте стабильный локальный файл. Без исполнения и проверки подписи, безопасности, совместимости.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `PESectionInspect /tmp/sample.exe`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

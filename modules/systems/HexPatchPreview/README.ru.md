# HexPatchPreview 0.1.0

Сравнивает вставленные hex-последовательности по смещению (до 8192 символов на поле), выводит изменения, добавленный и удалённый хвост, первые 256 отличий. Не патчит файлы, не определяет вставки, ничего не исполняет.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `HexPatchPreview "00 1A FF" "00 1B FF 26" 0`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

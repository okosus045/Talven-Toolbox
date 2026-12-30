# ByteOrderWorkbench 0.1.0

Строгий ввод 1/2/4/8 байтов hex, big/little endian как беззнаковое и знаковое число в дополнительном коде, hex и обратный порядок. Без чтения памяти или файлов.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `ByteOrderWorkbench "78 56 34 12"`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

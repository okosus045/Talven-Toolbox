# BinarySearchTrace 0.1.0

Отсортированный список знаковых целых до 256 значений; трасса lower/upper bound, число вхождений, позиция вставки и сравнения. Проверка стандартной библиотекой; неотсортированный ввод отклоняется.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `BinarySearchTrace "1,3,3,3,7,9" 3`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

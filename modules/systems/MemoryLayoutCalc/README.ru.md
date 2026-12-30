# MemoryLayoutCalc 0.1.0

Ручная раскладка последовательных полей с явными размером/выравниванием и пределом упаковки (степень двух). Поле выравнивается по min(alignment, pack), итог по максимальному эффективному выравниванию. Смещения и padding; не утверждение о реальном ABI компилятора.

## Сборка и запуск

```sh
cmake -S . -B build
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

CLI: `MemoryLayoutCalc "flag:1:1;value:8:8;count:4:4" 8`

`--help` lists arguments, `--self-test` tests core with active runtime checks, `--gui` opens native Windows controls (also default with no arguments on Windows).

Win32 GUI проверен сборкой, но запуск в Windows не проверялся. Linux CLI и синтетические тесты проверены. Данные локальны, без сети и изменения настроек.

MIT.

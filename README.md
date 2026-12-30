# Talven Toolbox

[English](README.en.md) · [Проверка](QA.md)

Общий репозиторий 182 выбранных инструментов Talven. Проекты сгруппированы по задачам, а не разбросаны по отдельным репозиториям. Каждая папка содержит исходный код, лицензию, тесты, инструкции и другие отслеживаемые Git-файлы исходного проекта **без изменений**. У всех модулей есть собственные команды сборки; они не объединены в один исполняемый файл.

## Начало работы

Из корня репозитория на Linux:

```sh
make
./toolbox groups
./toolbox list data
./toolbox search csv
./toolbox info CsvRowNumberer
make check
make test
```

Windows: для сборки общего нативного C++17 каталога в Developer PowerShell:

```powershell
cl /std:c++17 /EHsc /O2 /utf-8 src\toolbox.cpp /Fe:toolbox.exe
.\toolbox.exe groups
.\toolbox.exe info CsvRowNumberer
```

Сборка конкретного модуля (при наличии оригинального инструментария и локальных зависимостей):

```sh
tools/build-one.sh CsvRowNumberer build
tools/build-one.sh CsvRowNumberer test
```

```powershell
.\tools\build-one.ps1 -Module CsvRowNumberer -Mode build
```

Скрипты не устанавливают зависимости автоматически. Cargo запускается с `--offline --locked`. CMake использует исходный CMakeLists проекта; ознакомьтесь с его требованиями перед сборкой. Python-модули остаются самостоятельными; скрипт указывает на их исходный README. Не запускайте непроверенные модули.

## Структура

- `modules/data` — таблицы, анализ и форматирование данных.
- `modules/devtools` — форматы конфигураций, схемы, сборки и отчёты.
- `modules/windows` — системная диагностика.
- `modules/file-safety` — целостность и подготовка файлов.
- `modules/network` — диагностика сети.
- `modules/privacy` — локальные проверки перед передачей данных.
- `modules/minecraft` — анализ мира, логов и сохранений.
- `modules/text`, `modules/markdown` — обработка текста.
- `modules/images`, `modules/media`, `modules/documents` — медиа и документы.
- `modules/systems` — низкоуровневые инструментальные модули.

## Проверяемость

`catalog.json` содержит оригинальное имя, путь и точный Git commit по каждому модулю. `SOURCE-MANIFEST.json` фиксирует SHA-256 и Git blob каждого импортированного файла. `python3 tools/verify_sources.py` проверяет байты и наличие файлов.

Самостоятельные модули сохранили свои лицензии. Каталог и новые скрипты не меняют лицензии импортированных проектов. Этот репозиторий не заявляет, что все 182 программы прошли повторную нативную сборку; проверены перенос файлов и общий каталог.

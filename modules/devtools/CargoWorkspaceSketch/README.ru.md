# CargoWorkspaceSketch

Относительные ASCII-пути участников по одному на строку. Проверка дубликатов, регистра и вложенности, без обхода файлов, glob и запуска Cargo. TOML в JSON отчёте.

Rust stable, нативный интерфейс eframe, выбор локального файла или ручной ввод.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features

Параметр --option 2.

UTF-8 с ограничением размера, без сети. Сохранение только в новый явно выбранный файл. Существующий файл не перезаписывается. Компиляция GUI проверена в Linux; интерактивный GUI, Windows/macOS не проверены. MIT.

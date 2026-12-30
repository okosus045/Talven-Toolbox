# CsvNumberPrecisionLab

По одной десятичной ячейке на строку: знак, точка, максимум 38 цифр. Математическая точность представления IEEE 754 binary64 через факторизацию. Не полноценный CSV, без экспонент, без значений в отчёте.

Rust stable, нативный интерфейс eframe, выбор локального файла или ручной ввод.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features



UTF-8 с ограничением размера, без сети. Сохранение только в новый явно выбранный файл. Существующий файл не перезаписывается. Компиляция GUI проверена в Linux; интерактивный GUI, Windows/macOS не проверены. MIT.

# TextTokenCounter

Байты UTF-8, символы Unicode, графемы, слова Unicode, поля по пробелам, строки LF/CRLF. Не токенизатор языковых моделей. Без текста в отчёте.

Rust stable, нативный интерфейс eframe, выбор локального файла или ручной ввод.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features



UTF-8 с ограничением размера, без сети. Сохранение только в новый явно выбранный файл. Существующий файл не перезаписывается. Компиляция GUI проверена в Linux; интерактивный GUI, Windows/macOS не проверены. MIT.

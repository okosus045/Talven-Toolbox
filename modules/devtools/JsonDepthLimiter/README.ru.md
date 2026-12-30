# JsonDepthLimiter

Порог глубины JSON 0–100, корень имеет глубину 0. Пути используют порядковые номера, а не ключи; значения не отображаются. Дубликаты ключей запрещены.

Rust stable, нативный интерфейс eframe, выбор локального файла или ручной ввод.

    cargo run --locked
    cargo run --locked --no-default-features -- data.txt
    cargo run --locked --no-default-features -- data.txt --output new-report.json
    cargo test --locked --no-default-features

Параметр --option 8.

UTF-8 с ограничением размера, без сети. Сохранение только в новый явно выбранный файл. Существующий файл не перезаписывается. Компиляция GUI проверена в Linux; интерактивный GUI, Windows/macOS не проверены. MIT.

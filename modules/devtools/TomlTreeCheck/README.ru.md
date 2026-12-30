# TomlTreeCheck
[English](README.md)
Нативная проверка синтаксиса и дерева TOML. Счётчики типов, пути по сегментам (индексы массива) только по выбору. Скалярные значения не выводятся, детали ошибки скрыты. Названия ключей могут быть приватными. До 1 МиБ UTF-8, 20 тысяч узлов, глубина64, ключ1024 байта. Без выполнения и изменений, отчёт новым файлом.

    cargo run --locked -- settings.toml --include-paths
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

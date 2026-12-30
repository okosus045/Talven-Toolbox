# FilenameCollisionMap
[English](README.md)
Нативная карта гипотетических совпадений по явно вставленному/выбранному списку имён. Exact, Unicode casefold, NFC, NFC+fold, Windows-like (разделители, конечные точки/пробелы компонентов, NFC/fold). Реальные ФС могут отличаться; не проверяет реальные пути. Группы по строкам, имена только по выбору. 2 МиБ UTF-8/20 тысяч строк/1024 байта каждая. Без поиска файлов и переименования, отчёт новым файлом.

    cargo run --locked -- names.txt --mode nfc-fold
    cargo run --locked --features gui -- --gui

Код 0 нет групп, 1 коллизии, 2 ошибка. Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

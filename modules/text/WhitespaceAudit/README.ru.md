# WhitespaceAudit
[English](README.md)
Нативный аудит пробельных символов UTF-8: CRLF/LF/одиночный CR, табуляции, конечные ASCII пробелы/tab, завершающая новая строка. Опционально LF/CRLF, удаление конечных пробелов и фиксированная замена tab пробелами (не табстопы). Сохраняет наличие/отсутствие последней новой строки. Явный экспорт новой копии. Пробелы могут влиять на смысл кода и Markdown; проверяйте. Содержимое не выводится в сводке. 4 МиБ вход/32 МиБ выход.

    cargo run --locked -- file.txt --endings lf --strip-trailing --output copy.txt --confirm-normalize
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

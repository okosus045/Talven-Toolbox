# DuplicateLineReview
[English](README.md)
Нативная проверка повторяющихся строк UTF-8. Точное сравнение без окончания CRLF/LF/CR, опционально trim/нижний регистр Unicode. Группы по номерам с 1, сырой текст скрыт. Явная новая копия сохраняет первые вхождения с их исходными байтами и окончанием; смысл/финальная новая строка могут измениться. 4 МиБ/100 тысяч строк/128 КиБ строка, оригинал неизменён.

    cargo run --locked -- file.txt --output unique.txt --confirm-unique
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

# DocumentWordFrequency
[English](README.md)
Нативная частота токенов выбранного UTF-8 текста: Unicode буквенно-цифровые группы и combining marks, NFC, полный casefold по умолчанию или учёт регистра. Простая токенизация, не лингвистическая сегментация. Ранги/частоты без слов по умолчанию; слова явно по выбору, могут быть приватными. Без внешнего скачивания/отправки. 4 МиБ/200 тысяч токенов/100 тысяч различных/1024 байта токен/top1000. Отчёт новым файлом.

    cargo run --locked -- document.txt --top 50
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

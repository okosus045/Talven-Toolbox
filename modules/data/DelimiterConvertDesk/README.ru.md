# DelimiterConvertDesk
[English](README.md)
Нативное строгое преобразование разделителей comma/semicolon/tab/pipe. Кавычки в начале поля, удвоенные, записи LF/CRLF/CR, вложенные переводы строк сохраняются, пустая запись одно поле. Разная ширина сохраняется. Все выходные поля в кавычках, LF и финальный перевод. Содержимое включая формулы сохраняется, не выполняется и не обезвреживается; импортируйте как текст. Сводка без данных, новый файл явно. 8 МиБ/50 тысяч записей/1024 поля/1 млн ячеек/128 КиБ ячейка/24 МиБ выход.

    cargo run --locked -- records.csv --from comma --to tab --output copy.tsv --confirm-conversion
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

# CsvRowFilter
[English](README.md)
Нативная фильтрация строк comma CSV по явной колонке с 1 и условию eq/ne/contains/empty/nonempty, опционально trim/нижний регистр. Предпросмотр счётчиков, новая копия после подтверждения. Сохраняет значения включая формулы; не обезвреживает, импортируйте как текст. Для приватного условия используйте GUI или --value-file (история shell). До 8 МиБ UTF-8, 50 тысяч строк, 256 колонок, 1 млн ячеек/128 КиБ на ячейку.

    cargo run --locked -- records.csv --column 2 --op nonempty
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

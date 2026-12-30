# CsvWhitespaceProfile
[English](README.md)
Нативный профиль пробелов выбранных колонок CSV: пустые/только пробельные, начальные/конечные Unicode пробелы, tab, переносы внутри поля и потенциальное trim. Счётчики могут пересекаться. Без изменения/вывода ячеек и заголовков. 8 МиБ UTF-8, 50 тысяч записей, 256 колонок, 128 выбранных/1 млн ячеек/128 КиБ ячейка. Отчёт новым файлом.

    cargo run --locked -- records.csv --columns 1,3
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

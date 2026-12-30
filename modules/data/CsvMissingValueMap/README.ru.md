# CsvMissingValueMap
[English](README.md)
Нативная карта полноты CSV по выбранным колонкам и маркерам отсутствия. По умолчанию пустая строка; повторяемый --marker заменяет default (укажите --marker "" для пустой), exact с trim/нижним регистром. GUI тепловая карта первых 100 записей и счётчики колонок. Номера записей/колонок, без значений/заголовков/маркеров. 8 МиБ UTF-8/50 тысяч записей/256 колонок/64 выбранных/1 млн ячеек/128 КиБ ячейка, 32 маркера, 20 тысяч строк подробностей. Отчёт новым файлом.

    cargo run --locked -- records.csv --columns 1,3 --marker "" --marker NA --trim
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

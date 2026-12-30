# TextPrefixSuffixSearch
[English](README.md)
Нативный литеральный поиск начала/конца строк выбранного UTF-8 файла; оба условия — AND. Trim/нижний регистр опционально. CRLF/LF/CR. Счётчики и позиции (20 тысяч), явный предпросмотр первых 100 совпадений/1024 символа, контролы очищаются. Новый отчёт только метаданные даже при preview. Без изменений. 4 МиБ/100 тысяч строк, условие512 байт. Для приватного условия используйте GUI, не историю shell.

    cargo run --locked -- file.txt --prefix INFO --suffix done
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

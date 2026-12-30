# TextEncodingCheck
[English](README.md)
Нативная строгая проверка UTF-8 BOM, UTF-16 LE/BE BOM, кандидат UTF-8 без BOM. Неверные последовательности/суррогаты отвергаются, UTF32 и остальные кодировки не определяются. NUL и длина, без вывода текста. Валидность без BOM не доказывает исходную кодировку или что файл текстовый. Явная новая копия UTF-8 без BOM, видимые приватные данные остаются. 8 МиБ локальный файл, оригинал неизменён.

    cargo run --locked -- file.txt --output utf8.txt --confirm-conversion
    cargo run --locked --features gui -- --gui

Код 0 валидный кандидат, 1 неверный/неподдерживаемый, 2 ошибка. Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

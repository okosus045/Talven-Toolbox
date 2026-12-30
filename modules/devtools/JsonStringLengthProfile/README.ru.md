# JsonStringLengthProfile
[English](README.md)
Нативный профиль длин вложенных строковых значений JSON (без ключей): UTF-8 байты/Unicode scalar, корзины, nearest-rank P50/P95/P99, позиции 20 длиннейших. Значения скрыты, JSON pointer по выбору (могут раскрывать ключи, длинные пропускаются). Дубли и внутренние маркеры отвергаются. 2 МиБ/100 тысяч узлов/глубина64/ключ4096 байт. Без изменений, отчёт новым файлом.

    cargo run --locked -- records.json --bytes --include-paths
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

# JsonBooleanProfile
[English](README.md)
Нативный строгий профиль частот boolean/null JSON по структурным путям поля. Индексы массива объединяются в ArrayItem, отличимый от ключей объекта; счётчики true/false/null/других типов в том же поле. Отсутствие поля не null. Без сырых значений и ключей по умолчанию, пути по выбору. Дубли и внутренние маркеры отвергаются. 2 МиБ/100 тысяч узлов/глубина64/25 тысяч групп/16 МиБ бюджет групповых путей; пути до1024 байт/8 МиБ суммарно. Отчёт новым файлом.

    cargo run --locked -- records.json --include-paths
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

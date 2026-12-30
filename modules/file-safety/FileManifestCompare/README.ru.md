# FileManifestCompare
[English](README.md)
Нативное Rust/egui сравнение двух явно выбранных SHA-256 манифестов JSON или SHA256SUMS. Считает добавленные/удалённые/изменённые и совпавшие записи. Имена только по выбору, значения хеша не экспортируются. Не сканирует целевые файлы, не меняет исходники, отчёт только новым файлом. До 4 МиБ, 25 тысяч записей, UTF-8; дубли и опасные пути отклоняются.

    cargo run --locked -- old.json new.txt --include-names
    cargo run --locked --features gui -- --gui

Тесты: cargo test --locked --all-features. MIT. GUI компилируется; видимый интерфейс и Windows не проверены.

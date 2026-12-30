# XmlNamespaceIndex
Локальная сводка XML: элементы/атрибуты, используемые и доступные URI namespace, без namespace, различные расширенные имена и глубина. Нативный GUI и CLI, новый JSON. Имена/URI по явной опции, текст и значения атрибутов не выводятся. DTD/entities запрещены.
```sh
cargo run --release -- --gui
cargo run --release -- document.xml --include-names --json
cargo test --no-default-features --locked
```
До 8 МиБ UTF-8/200 тыс узлов/20 тыс различных имён, глубина 256, 2 млн посещений namespace. URI — идентификаторы, не загружаются; in-scope включает встроенный XML namespace. Не полный валидатор схемы. MIT.

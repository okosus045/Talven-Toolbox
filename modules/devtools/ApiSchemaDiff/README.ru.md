# ApiSchemaDiff
Локальное сравнение OpenAPI 3.0/3.1 JSON: добавленные, удалённые и изменённые пути и HTTP-методы, точные различия JSON-поддеревьев параметров, запросов, ответов, security и остальных полей. Отдельно components/global security. Нативный GUI и CLI, новый JSON, маршруты только по явной опции.
```sh
cargo run --release -- --gui
cargo run --release -- old.json new.json --json
cargo test --no-default-features --locked
```
Не полная проверка схемы или совместимости; описание/порядок массива учитываются, refs не разрешаются, сеть не используется. До 8 МиБ на файл/5000 путей/10000 методов; дубликаты ключей JSON запрещены. MIT.

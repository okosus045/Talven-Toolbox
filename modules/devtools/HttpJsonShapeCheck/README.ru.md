# HttpJsonShapeCheck
Локальная проверка введённого JSON по заданным путям Pointer и типам: совпадения, обязательные/необязательные пропуски, несовпадения. Нативные редакторы, CLI, новый JSON без значений. HTTP-запросы не выполняются.
```sh
cargo run --release -- --gui
cargo run --release -- body.json --expect fields.json --json
cargo test --no-default-features --locked
```
Ожидания — JSON-массив pointer/type/required (по умолчанию true). Типы object,array,string,number,boolean,null. Pointer RFC6901-поднабор; без полной схемы или HTTP-теста. До 8 МиБ JSON/1 МиБ ожиданий/1000 проверок, дубликаты ключей запрещены. MIT.

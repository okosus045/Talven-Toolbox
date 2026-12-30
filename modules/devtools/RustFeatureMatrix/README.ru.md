# RustFeatureMatrix
Локальный разбор Cargo.toml (файл или вставленный текст), граф feature, implicit optional зависимости, синтаксис dep и внешних feature, неразрешённые простые ссылки, примеры циклов DFS и транзитивное замыкание локальной feature. Нативный GUI и CLI, новый JSON.
```sh
cargo run --release -- --gui
cargo run --release -- Cargo.toml --feature default --json
cargo test --no-default-features --locked
```
Лексическое приближение, не разрешение Cargo: условия target игнорируются, workspace/внешние feature не раскрываются. До 2 МиБ/1000 feature/10000 рёбер, до 100 примеров циклов. Не запускает Cargo или скрипты, без сети. MIT.

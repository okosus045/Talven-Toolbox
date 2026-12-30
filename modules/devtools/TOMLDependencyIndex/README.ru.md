# TOMLDependencyIndex
Локальный лексический индекс Cargo.toml: имя зависимости, package rename, нормализованное semver-требование, тип источника registry/git/path/workspace/mixed, область, число feature. Нативный GUI и CLI, новый JSON. URL, значения registry/path, условия target и ошибочные версии не выводятся. Cargo не запускается.
```sh
cargo run --release -- --gui
cargo run --release -- Cargo.toml --json
cargo test --no-default-features --locked
```
Корневые/build/dev, workspace и target-группы отдельно (без вычисления условий). Не разрешение зависимостей, lockfile или проверка уязвимостей. 2 МиБ/10 тыс записей, дубликаты ключей запрещены. Без сети или изменения исходников. MIT.

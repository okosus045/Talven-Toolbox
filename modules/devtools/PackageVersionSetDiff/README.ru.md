# PackageVersionSetDiff
Сравнение ручных списков package=SemVer. Нативные редакторы, CLI: добавленные, удалённые, повышенные/пониженные версии, только build metadata, неизменные. Имена/версии по явной опции, новый JSON. Без реестров, установки пакетов или гарантий совместимости.
```sh
cargo run --release -- --gui
cargo run --release -- old.txt new.txt --include-details --json
cargo test --no-default-features --locked
```
Одна строка name=version, # комментарии, точный регистр, дубликаты запрещены. SemVer precedence без build metadata. 2 МиБ/20 тыс строк, 256 байт имя/версия. MIT.

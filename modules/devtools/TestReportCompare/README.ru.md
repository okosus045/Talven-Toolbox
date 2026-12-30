# TestReportCompare
Локальное сравнение двух JUnit XML по иерархии suite/classname/name: добавление/удаление, статусы, pass→nonpass и обратно. Нативный GUI и CLI, новый JSON; имена тестов только по явной опции, сообщения ошибок/stdout не копируются. DTD/entities запрещены.
```sh
cargo run --release -- --gui
cargo run --release -- old.xml new.xml --json
cargo test --no-default-features --locked
```
Обычные failure/error/skipped, без outcome/status считается pass, неизвестные/конфликтные неизвестны. Дубликаты ID отклоняются. Не запуск тестов/гарантия корректности. До 8 МиБ/200 тыс узлов XML/50 тыс тестов. Без сети, изменения исходников. MIT.

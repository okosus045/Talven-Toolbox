# RegexPlaygroundSafe
Нативный локальный стенд Rust regex: образец, выражение, флаги, подсветка совпадений, координаты групп, отмена и новый JSON-отчёт. Исходный текст и выражение не входят в отчёт.
```sh
cargo run --release -- --gui
cargo run --release -- sample.txt --pattern 'error.+' --ignore-case --json
cargo test --no-default-features --locked
```
Без lookaround/backreference. Текст до 256 КиБ, шаблон до 4096 байт, лимиты компиляции/DFA и групп, до 2000 совпадений; кооперативный лимит 2с между совпадениями, не жёсткий таймер. Смещения байтов, строки/скалярные столбцы. Без сети или изменения исходников. MIT.

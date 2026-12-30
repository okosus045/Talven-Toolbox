# MarkdownFootnoteCheck
Локальная сверка Markdown сносок [^label] и определений [^label]: — отсутствующие, неиспользуемые, повторные определения с номерами строк. Нативный GUI и CLI, новый JSON без текста определений.
```sh
cargo run --release -- --gui
cargo run --release -- article.md --json
cargo test --no-default-features --locked
```
Упрощённый синтаксис, Unicode casefold и нормализация пробелов, распространённые блоки/inline code и escaped ссылки пропускаются. Не полный GFM/CommonMark. До 4 МиБ/100 тыс строк/50 тыс вхождений, ID до 256 символов. Без сети или изменения исходников. MIT.

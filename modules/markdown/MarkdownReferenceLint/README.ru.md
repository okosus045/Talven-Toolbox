# MarkdownReferenceLint
Локальная сверка явных reference-style ссылок [text][id], [id][] с определениями [id]: destination: пропуски, дубликаты, без явного использования. Нативный GUI и CLI, новый JSON. URL назначения не копируются и не загружаются.
```sh
cargo run --release -- --gui
cargo run --release -- document.md --json
cargo test --no-default-features --locked
```
Простой поднабор, casefold/пробелы ID, обычные блоки кода пропускаются. Shortcut [id] не анализируется, «unused» — без явной ссылки, не окончательно мёртвое определение. Без вложений/HTML/многострочного синтаксиса. 4 МиБ/100 тыс строк/50 тыс вхождений. MIT.

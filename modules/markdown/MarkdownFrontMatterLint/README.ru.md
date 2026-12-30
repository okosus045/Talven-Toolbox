# MarkdownFrontMatterLint
Локальная проверка Markdown front matter: блок --- в начале, дубликаты/обязательные ключи, поля title/date/draft/tags. Нативный GUI и CLI, новый JSON только с именами, строками и кодами.
```sh
cargo run --release -- --gui
cargo run --release -- post.md --require title --require date --json
cargo test --no-default-features --locked
```
Строгий плоский YAML-поднабор, простые/кавычечные скаляры, JSON-списки. Нет тегов/якорей/алиасов/вложений/блоков/inline комментариев или исполнения. Дата YYYY-MM-DD, tags список строк. До 4 МиБ файла/128 КиБ и 2000 строк метаданных. Не общий YAML. MIT.

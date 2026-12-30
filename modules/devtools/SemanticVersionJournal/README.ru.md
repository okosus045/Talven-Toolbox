# SemanticVersionJournal
Ручной журнал релиза: текущая стабильная SemVer, категории изменений, предложение следующей версии и предпросмотр Markdown. Нативный GUI и CLI, новая записка без перезаписи.
```sh
cargo run --release -- --gui
cargo run --release -- 1.2.3 --change 'fix=Correct bug' --output release.md
cargo test --no-default-features --locked
```
breaking→major (включая 0.x), feature→minor, fix→patch, docs/other→без изменения. Не автоматическая проверка совместимости; без prerelease/build, до 1000 однострочных пунктов до 4096 байт. Без сети, изменения версии или публикации. MIT.

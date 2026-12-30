# JsonSchemaExampleMaker
Локальная генерация минимального синтетического JSON по строгому поднабору JSON Schema. Нативный редактор и CLI, предпросмотр, явное копирование/новый JSON. Неподдерживаемые ключи отклоняются, без refs, default/examples/enum.
```sh
cargo run --release -- --gui
cargo run --release -- schema.json --output synthetic.json
cargo test --no-default-features --locked
```
Тип object с properties/required/additionalProperties bool, массив items/minItems/maxItems до100, строка minLength/maxLength до4096, integer/number minimum/maximum целочисленные литералы ±1e9 (дробные/экспоненциальные границы отклоняются), boolean/null. Только необходимые поля, строки x, числа ближайшие к 0. Аннотации title/description игнорируются. Не общий валидатор и не разрешение ссылок. 2 МиБ/глубина16/10 тыс узлов. MIT.

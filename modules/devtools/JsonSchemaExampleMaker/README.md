# JsonSchemaExampleMaker
[Русский README](README.ru.md)
Generate a minimal deterministic synthetic JSON example for a strict subset of local JSON Schema, native editor/CLI, preview/copy/new JSON. Unsupported keywords fail closed, no refs fetched/evaluated, no examples/default/enum reuse.

```sh
cargo run --release -- --gui
cargo run --release -- schema.json --output synthetic.json
cargo test --no-default-features --locked
```
Supported explicit single type: object properties/required/additionalProperties(bool; only required generated), array items + minItems/maxItems ≤100, string minLength/maxLength ≤4096 (x fill), integer/number minimum/maximum exact integer literals within ±1e9 (0 clamped, integer feasibility), boolean false/null. Optional title/description strings and known draft-07/2020-12 $schema declaration ignored. Entire schema subset checked including unused properties; no refs, formats, const, enums, patterns, combinations, exclusive bounds, etc. 2MiB input, depth16, 10k schema/output nodes, 2MiB output. Fractional/exponent numeric bounds are unsupported and rejected; not a full JSON Schema validator. MIT.

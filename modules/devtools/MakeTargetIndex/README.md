# MakeTargetIndex
[Русский README](README.ru.md)
Local static index of literal Makefile targets and dependencies: explicit file or pasted text, filter targets/phony, report rule locations and dependency names without literal rules. Native GUI/CLI, new JSON only. Recipes are skipped, never executed or exported; no make, shell, variable expansion, includes or filesystem dependency checks.

```sh
cargo run --release -- --gui
cargo run --release -- Makefile --json
cargo test --no-default-features --locked
```
Simple literal single-line target: dependencies and .PHONY declarations. Continuations, wildcard/pattern, variables, assignments, order-only, inline recipes and complex directives omitted/counted. Conditional rules may still be indexed without evaluating branch (lexical only). Unresolved literal dependencies may be input files, not errors. 4MiB/100k lines/10k targets/50k edges. MIT.

Custom .RECIPEPREFIX declarations are rejected rather than interpreting non-tab recipes.

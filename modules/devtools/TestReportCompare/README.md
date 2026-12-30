# TestReportCompare
[Русский README](README.ru.md)
Compare two local JUnit XML reports by suite hierarchy/classname/test name: added/removed tests, status changes, pass→nonpass and nonpass→pass. Native desktop and CLI, new JSON, optional test identifiers. Never exports failures/stdout/stderr or messages. No execution/network; XML DTD/entities disabled.

```sh
cargo run --release -- --gui
cargo run --release -- old.xml new.xml --json
cargo test --no-default-features --locked
```
Conventional testcase child failure/error/skipped; absent outcome/status treated as pass, unknown or conflicting outcome unknown. Duplicate identities rejected. Not test execution, full JUnit dialect support or correctness guarantee. 8MiB/file, 200k XML nodes, 50k testcases. Report only identifiers explicitly included. MIT.

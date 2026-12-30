# ContrastLens 0.2.0
[English](README.md)
Нативный Rust-калькулятор контраста непрозрачных sRGB цветов. Пороги AA/AAA, варианты HSL с проверкой реальных RGB, выбор цвета, обмен, предпросмотр текста, интерактивная матрица 2–24 цветов и копирование. Python не требуется. Проверки используют неокруглённые отношения; это не полный аудит доступности.
- Интерфейс: `cargo run --release -- --gui`
- CLI: `cargo run --release --no-default-features -- check "#777" "#fff" --json`
- Матрица: `cargo run --no-default-features -- palette "#000" "#fff" "#777" --json`
- Тесты: `cargo test --locked`
MIT. Без сети и телеметрии.

**Версия 0.2.0**: нативный порт. Предыдущая Python-версия 0.1.0 сохранена для совместимости и отката; для новой сборки Python не нужен. Windows runtime и визуальный GUI не подтверждены.

[Архив исходников 0.2.0](ContrastLens-0.2.0-native-source.zip)

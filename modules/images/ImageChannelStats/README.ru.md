# ImageChannelStats

[English](README.md)

Локальный PNG с одним кадром, декодирование RGBA8: четыре гистограммы по 256 значений, средние и подсчёт альфы. 32 МиБ/24 Мп/8192, RGB прозрачных пикселей учитывается; 16 бит преобразуется в 8 бит. Не эталонная колориметрия. Без OCR, сети, метаданных или изменений.

Сборка: `cargo build --release --locked`; нативный GUI без аргументов. CLI: `cargo run --locked --no-default-features -- examples/synthetic.png`. Тесты: `cargo test --locked --no-default-features`. MIT.

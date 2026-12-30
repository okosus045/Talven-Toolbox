# PhotoPrintMath

[English](README.md)

Расчёт эффективных PPI изображения для размеров печати в мм, необходимых пикселей и размера при целевых PPI. Разница пропорций информационная, без гарантии качества. DPI принтера отличается от PPI изображения.

Сборка: `cargo build --release --locked`; нативный GUI без аргументов. CLI: `cargo run --locked --no-default-features -- 1200 1800 --mm 101.6 152.4 --ppi 300`. Тесты: `cargo test --locked --no-default-features`. MIT.

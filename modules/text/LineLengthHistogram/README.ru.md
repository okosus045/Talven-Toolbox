# LineLengthHistogram
[English](README.md)
Нативная гистограмма длин вставленного/выбранного UTF-8 текста: байты или Unicode scalar, корзины, мин/макс, nearest-rank P50/P90/P95/P99, позиции 20 самых длинных строк. CRLF/LF/CR исключены, после финального перевода нет лишней строки. Не графемы/визуальная ширина. Без текста/пути в сводке, 4 МиБ/100 тысяч строк, отчёт новым файлом.

    cargo run --locked -- file.txt --bytes
    cargo run --locked --features gui -- --gui

Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

# BackupFreshnessAudit
[English](README.md)
Нативная проверка давности заявленных резервных копий по выбранной дате и политике. JSON: [{"label":"Work","last_success":"2024-02-29","max_age_days":7}]. Null — неизвестно, будущая дата отмечается. Читается только манифест (1 МиБ, 10 тысяч строк), не копии. Не проверяет восстановление/целостность. Имена скрыты; отчёт только новым файлом.

    cargo run --locked -- manifest.json --as-of 2024-03-01
    cargo run --locked --features gui -- --gui

Код 0 актуально, 1 нужна проверка, 2 ошибка. Тесты cargo test --locked --all-features. MIT. Видимый GUI/Windows не проверены.

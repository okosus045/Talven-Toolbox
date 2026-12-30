# DNSRecordLint 0.1.0
Offline syntax checker for one explicitly entered DNS IN record: absolute non-root ASCII owner, decimal TTL limited to 2^31-1, A/AAAA/CNAME/NS/PTR/MX/TXT subset. TXT single quoted ASCII string, no escapes; no relative names, wildcard, directives, multiline, null MX, internationalized Unicode labels, DNSSEC or zone-wide checks. No DNS queries or network. Acceptance is not domain availability, correctness or security.
Build CMake -S . -B build then cmake --build build; Windows Desktop native GUI, Linux CLI. Example DNSRecordLint example.test. 3600 IN A 192.0.2.10. For TXT quote entire record as one shell argument, e.g. 'example.test. 60 IN TXT "hello"'. --self-test: 14 always-active checks. MIT C++17. Windows GUI runtime unverified.

# Русский
Офлайн-проверка синтаксиса одной DNS-записи IN: абсолютное ASCII-имя, TTL, A/AAAA/CNAME/NS/PTR/MX/TXT. TXT — одна строка в кавычках без экранирования. Нет проверки всей зоны, DNSSEC, относительных имён, wildcard и директив; DNS-запросов нет. Принятие записи не гарантирует её доступность или корректность. Сборка CMake, Windows Desktop, Linux CLI, 14 проверок в Release, MIT. GUI Windows не запускался.

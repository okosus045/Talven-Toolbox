# LogRotationPlan 0.1.0
Simulate oldest-first retention of closed log sizes supplied by you, under a count and total MiB limit. Whole MiB only, newest suffix retained; no compression/time/active-log model. No paths accepted, no file reads or deletion.
Build CMake -S . -B build then cmake --build build; Windows Desktop native GUI and Linux CLI. Example: LogRotationPlan 3 250 100 80 50 90 40. Run --self-test. C++17 MIT.

# Русский
Моделирование ротации закрытых журналов: ввод количества, бюджета MiB и размеров от самого старого к новому. Исключаются самые старые до соблюдения обоих ограничений. Только целые MiB, без учёта сжатия, времени и активного журнала. Не открывает и не удаляет файлы. CMake, Windows Desktop, Linux CLI, --self-test, MIT.

Self-test: 9 always-active checks, including invalid input, retained in Release builds (NDEBUG). Actual Windows GUI runtime is not verified; GUI source is native Win32.

Тест: 9 активных проверок, включая ошибочный ввод, работают и в Release. Запуск GUI на Windows не проверен.

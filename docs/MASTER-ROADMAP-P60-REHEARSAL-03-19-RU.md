# P60/P62 — локальный кандидат после доработок радара, контекста и редакционного журнала
25.12.2026 UTC+04, 03:18–03:19. База 9492f500ba48ba828c7e7cef737544d7cb18290e. Всё offline; боевой сервер не менялся, $0.

Полная регрессия: replay 183, context 80, events 42, signals 21, brief 12, quality 13, runtime 8, workspace 16 = 375/375. Три дополнительные проверки действительных SQLite/HTTP-сценариев (newsdesk, auction, official update) PASS. Полный suite выявил KeyError на старой format-only complaint карточке (event_id без schema), исправлено через совместимый выбор event_id, весь затронутый workspace suite 16/16 повторён. Остальные наборы не менялись после исправления.

Source-only архив: 114 файлов, 1 818 743 байта, ZIP 540 063 байта, SHA256 5593c51d96af3a02bbe1ce8adb13d52d8af1a434ab3dedfac76aaed4f8989313. Сборка по research/local-release-manifest.json, распаковка только в новый staging, compileall и импорты review_targets, workspace, observed_context, observed_drafts, observed_plan, rules успешны. Все 5 preview-флагов false. Реальный VPS app/schema, визуальная приёмка, точность на реальном историческом материале не проверены; архив не установщик и не разрешение на деплой.

Воспроизведение: python -m ops.build_local_candidate build --root . --manifest research/local-release-manifest.json --out candidate.zip; python -m ops.build_local_candidate stage candidate.zip isolated-candidate. В архиве отсутствуют секреты, config, кэши, базы, логи и медиа. P58, P63+ открыты.

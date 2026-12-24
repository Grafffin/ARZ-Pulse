# Теневой V7: реальный ограниченный пилот

24.12.2026 13:45 UTC+4 владелец явно разрешил пилот и диагностику.
Действующая версия до выкладки: app.py SHA256
badebfb3f26d7441c333cb49b7ccf49855890cea3b198581ce5ef3c67f639c9e.
Собран минимальный кандидат research/forum-v7/build_pilot.py
от точных байтов этой версии, только три diff hunks (ключ диагностики,
самодостаточный shadow extractor, вызов в уже существующем ingest).
Без fixture UI, других изменений ветки или дополнительных зависимостей.
SHA256 кандидат:
4a1b5bfa4b252745e9f5cc085479995e23c92a2ef16a3b2f30318bc60caf1056,
672711 bytes, expiry epoch 1798148699 (25.12.2026 01:44:59 UTC+4),
не более 512 свежих current tokens. Встроенный флаг активен до expiry
при отсутствии выключающего env; branch source остаётся default-off.
Сборка python compile, локальный actual-ingest fixture, legacy reply
resolution и health endpoint regression прошли на самом кандидате.

13:50 UTC+4: штатный ограниченный deploy-helper с ADMIN2 подтвердил
DEPLOYED, active, HTTP 401 с прежним challenge, SHA совпал,
backup release-25uwkep2, free_bytes=16524849152. Заменён только app.py.
OCR, panel_ui, radar, semantic SHA неизменны. Никаких новых источников,
дополнительных API вызовов, моделей, автопубликации или изменения sshd.
Откат: прежний точный app.py через штатный helper с expected текущим
SHA, без удаления данных. Shadow таблицы не удалять автоматически,
при истечении срока или откате запись прекращается.

## Агрегатная диагностика
Раньше Q2 ключ отдавал только фиксированные страницы. Владелец разрешил
расширить именно диагностику. Подготовлен отдельный upgrade
ops/upgrade_q2_diagnostics.py: проверяет точный старый SHA
bbea4a310bf75ea660e04ea1b9f7945c17d5c6b90eb52d9ebc8ec2b3ee4caf75,
атомарно заменяет только ранее созданный root-owned Q2 gateway.
Новый gateway ops/q2_gateway_diag.py SHA256
466ac56b03744f2ca0db38612d2cc6eb252d9c7f1aec63826be3861cd4d77ae4.
Точная команда q2-diagnostics-v1 вызывает только локальный
127.0.0.1:8788/healthz/editorial-diagnostics, без proxy/redirect,
ограничение времени и размера, проекция whitelist только агрегатов
shadow и reply families/comparisons, без raw/URL/имени/ключей.
Кэш 5 минут с checked_at. Все пять Q2 sample pages, та же expiry, ключ
и запрет shell/forwarding остаются. Старый deploy-helper не меняется.
39/39 quality tests (пять дополнительных тестов диагностического доступа).
13:52 UTC+4 владельцу передана одна root команда установки; пока
не подтверждена. Реальную статистику shadow нельзя утверждать
до успешного получения агрегатов. $0.

13:53 UTC+4: `quality/shadow_diagnostics.py` отделяет полноту извлечения от точности, число новых сохранённых наблюдений от изменения текущих ревизий (churn), кэш от новой проверки. 4 новых tests, 43/43 quality. Реальная диагностика пока ожидает подтверждения установки.

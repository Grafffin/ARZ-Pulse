# R0 · P00–P01, 25.12.2026 UTC+04

Время: 00:53:30–00:57:14. По новой прямой команде владельца основной план — [Master Roadmap](ARZ-Pulse-Master-Roadmap-RU.md), P00–P69. Прежняя дорожная карта — исторический журнал. Исходник документа прочитан в двух окнах, 1361 строка, 70 уникальных задач и 126 правил каталога. Сохраняется полный текст, завершающий перевод строки восстанавливает размер исходного файла 292658 байт.

## P00 — принят локально

- Ветка `dot/collector-stability` через подключённый GitHub, HEAD **395f8ea2a1e757c1825eb62c936fcfddf06f7314** совпадает с базой новой карты. Разница после 395f8ea на старте отсутствует. По сравнению с моей прежней фиксацией a5e9099: 7 чужих последующих коммитов, 0 позади, 24 изменённых пути (ниже). Они сохранены, не сброшены.
- Последний HEAD: Route conflicting complaint evidence to review and retain answer reversions. Проверены AGENTS, README, journal после 8d9a867/8ca72d1/a48f157/201112a, оба handoff, Opus audit и вся новая карта. Ранее сделаны дозагрузка оригинала, ретро v2, конфликт/смена редакции, карточка/HTML; это не подтверждает production.
- Проверены доступные модели (Luna/Sol/Terra/Astra), без платных внешних вызовов. Работа одним координатором, последовательно; не дублировать готовые решения.
- Linux x86_64, Python 3.12.16, SQLite 3.55.0, Pillow 13.0.0, jsonschema 4.26.0. Изолированная локальная копия выбранных исходников/тестов от зафиксированного SHA, не настоящий git checkout. Для 5 основных файлов Git blob-хеш совпал. ADMIN2 offline, фактически установленная версия VPS не проверена. Последний исторический V7 показал 42 наблюдения, 0 новых фактов (журнал; не новый замер). История старого V7 и ретро не выдаётся за свежую.
- Не запускать production, внешний сбор, модельные маршруты, публикацию или ARZDATA/Discord; разрешение на текущую разработку не означает разрешение на деплой. Ветка private, секреты и сырые данные не коммитятся. Полевые P63+ отдельно.

### Изменения после прежней фиксации
- `AGENTS.md` (modified)
- `app.py` (modified)
- `cases/brief/__init__.py` (modified)
- `cases/brief/render.py` (modified)
- `cases/brief/store.py` (modified)
- `docs/ARZ-PULSE-ROADMAP-RU.md` (modified)
- `docs/CASE-RESEARCH-DESK-RU.md` (added)
- `docs/FORUM-48H-RETRO-RU.md` (modified)
- `panel_ui.py` (modified)
- `quality/complaint_desk.py` (added)
- `quality/current_lead.py` (added)
- `quality/lead_view.py` (added)
- `quality/retro_result.py` (modified)
- `research/forum-replay/replay.py` (modified)
- `tests/brief/test_asset_revisions.py` (added)
- `tests/check_current_lead.py` (added)
- `tests/quality/test_complaint_desk.py` (added)
- `tests/quality/test_retro_result.py` (modified)
- `tests/test_forum_original_restore.py` (added)
- `tests/test_forum_queue_dashboard.py` (modified)
- `tests/test_forum_recent_backfill.py` (modified)
- `tests/test_forum_retro.py` (modified)
- `tests/test_lead_view.py` (added)
- `tests/test_panel_compact.py` (added)

### Карта внешних зависимостей

| Группа | Реализация / зависимость | Статус проверки / ограничение |
|---|---|---|
| SQLite + HTTP | app.py, panel_ui.py, Python stdlib, WAL, локальный auth; preview routes disabled | локальная временная БД, localhost HTTP; без production DB |
| Форум | ArizonaAI, key-file, exact post IDs/current revision, request metrics/cooldown; new original-recovery slot & replay v2 | HTTP синтетически, фактическое ретро 77/40/0 историческое; повтор не подтверждён |
| Telegram | Telethon + session/authorized public sources, media lifecycle | fixture stubs; не проверены живые подключения, edits/deletes |
| YouTube/RUTUBE | метаданные, точные видео-указатели, кэш | не подтягивать контент без права; не проверены свежие каналы |
| Official help / ArzHub | HTTP/robots, articles/changes; вторичные источники | прошлые тесты, новых внешних запросов нет |
| VK/Twitch/TikTok и остальные | предварительные методы/ключи/авторизация | не расширять до отдельной команды; ARZDATA/Discord paused |
| Роль, игровой ID, активы, списки | cases/context, source-linked evidence, локальный план | не доказана доступность поставщиков; исключено установление реальных личностей |
| OCR / медиа | Pillow, tesseract subprocess, ресурсные границы | только Pillow import; OCR stub в app fixtures, не эксплуатационная проверка |
| Model & embeddings | semantic.py, OpenRouter, локальные embeddings, sqlite ledger | оплата 0, модельные маршруты не запускались; P07 и P54 отдельно |
| ОС/развёртывание | resource/fcntl, systemd, ограниченные gateway/deploy helper | Linux local; реальная конфигурация/SHA/состояние VPS неизвестны, не пытаться обходить ключ |

## P01 — локальная вертикаль пройдена

Базовые файлы взяты по pinned SHA, никакой production-конфигурации; app tests копируют app.py во временную директорию с фиктивными source/password и модульными заглушками Telethon/semantic/radar/ocr, локальный HTTP только loopback. Никаких внешних запросов; $0.

**До изменений** `python3 tests/check_current_lead.py` PASS: реальная запись исходного заявления/ответа, timeline → current_lead → HTML, проверка конфликтов, повторных токенов. Найдены недостающие утверждения: не проверялся актуальный HTML после редактирования выбранного ответа A→B→A, а EventV1 schema test молча пропускался из-за абсолютного пути `/tmp/arz-k0`.

**Изменения:** `tests/check_current_lead.py` — дополнительное повторное наблюдение выбранного ответа через реальную запись SQLite и reconcile, затем свежий brief, исходная ссылка и current lead HTML; B не показывает A, вернувшийся A не показывает B, токен возврата новый, повтор A→A тот же, gate не позволяет публикацию и не подтверждает полномочия. `tests/events/test_events.py` — schema берётся из корня текущего checkout, отсутствие файла — ошибка. Production код не изменён.

### Воспроизведение (PYTHONPATH=$PWD, Python 3.12, Linux)
- compile app.py panel_ui.py semantic.py radar.py: PASS.
- contracts/check_case_v1.py: 9 негативных structural PASS.
- tests/check_current_lead.py: исходный и расширенный PASS.
- tests/brief: 11/11; localhost preview 401/404/200/403/400.
- tests/decisions: 52/52; context 42/42; quality 70/70; signals 31/31; events 43/43 (до: 42 PASS + 1 skip, после: без skip); replay 7/7.
- tests/cases/check_case_v1_quality.py: 42/42 (13 positive/29 negative), packet-local; replay_adapter_scenarios.py + check_adapter_replay.py: 13/13.
- tests/test_forum_original_restore.py PASS; test_forum_retro.py PASS (3 printed checks); test_editorial_newsdesk.py PASS (401/200); test_panel_compact.py 4/4; test_lead_view.py 3/3.
- run_radar_v1.py + check_replay.py: 12/12, 1 eligible/detected, 0 false merges/splits/dupes (synthetic only).
- Всего 263 unittest из указанных каталогов (без пропуска после исправления); остальные индивидуальные скрипты и replay приведены отдельно. Не считать сумму перекрывающихся проверок оценкой реальной точности.
- UI проверен по HTML и HTTP, **не визуально в браузере**; P40/P49 остаются открыты. Нет production DB, внешняя проверка и действующий ретропрогон не подтверждены. R0 целиком ещё не принят: P02–P09 остаются.

## Следующая работа

P02: взаимоисключающие причины пробелов оригинала на доступных v1/v2 полях, unknown в отсутствие доказательства, строгие инварианты суммы. P03: контролируемые fixture clocks/examples и изоляция. Затем по порядку зависимостей P04–P69; не переписывать существующие зелёные функции. Для каждого этапа отметить фактический scope, тест, отсутствие внешних трат, ограничения и следующий ID.

# CaseV1 K4 — офлайн вертикаль редакции

24.12.2026, 12:40–12:51 UTC+04. Base `bbf29933958e7276937cf5f027bcab01ec925f02`. K1–K3 выполнены параллельно, интегрированы координатором. Новые компоненты только локальный стенд; на VPS версия 0.13.112 осталась без изменений, доступ восстановлен по status active/401, SHA совпали. Никаких новых API/моделей, $0. Автопубликация недоступна. Источники fixture и игровые псевдо-ID синтетические, никаких реальных персонажей/профилей.

## Что работает

- K1 `cases/decisions`: точный текущий снимок text+visible, извлечение ограниченного типа/срока/причины/пункта/ответа/апелляции. Неподтвержденные полномочия не превращают формулировку в решение. Коррекция предыдущего ответа требует прямой ссылки на точный документ и ревизию, обе текстовые формы, attested role at event и хронологию. Дата сама не отменяет прошлое. 27/27.
- K2 `cases/context`: игровое scope, доказанный case-local стабильный game ID, canonical digest привязки, только поступившие synthetic structured facts, явные роль/объект/статус/список/реакция/видео указатель. Не делает profile search; откат при неправильном сервере, смене владельца, сроке, конфликте. Оценка объекта только при доказанном владении в fixture, явная игровая валюта, диапазон; нет подсчета богатства или вывода о личной жизни. 42/42.
- K3 `tests/cases`: независимый packet-local validator, 42/42 (13 позитивных,29 негативных); отдельная интеграционная спецификация 13 сценариев; исходный r04 был неоднозначен, QA независимо разделил его на unlinked conflict и linked reversal с явной ссылкой. Реальный replay адаптеров K4: 13/13 PASS, обе ветви проверены; без прямой ссылки нет supersession. Ничего не подменяли «верным итогом» вручную; `replay_adapter_scenarios.py` преобразует нейтральные fixtures в синтетические входы K1/K2, прогоняет три раза (normal/replay/reordered) и проверяет независимым QA.
- K4 `cases/brief`: stable case ID от anchor, canonical digest, CaseV1 structural/semantic guards, current revision map (передается trusted fixture caller); доказательства/claims/timeline/reasons/missing/конфликты, `watch/research/draft` и `publication_ready=false`. Не повышает статус claims, просроченный/отозванный evidence инвалидирует результат. Один предполагаемый вывод не публикуется. `CaseStore` — только локальная временная SQLite, idempotent revision, история, read-time актуальность. `case_card_html` — русская карточка с фактами, ходом дела, ссылками на доказательства, пробелами; отдельный fixture preview route через прежний auth, localhost, отказ proxy headers and unknown query. Route disabled by default и не имеет доступа к production data. **9/9** интеграционных/HTTP проверок, включая 401/404/200/403/400 и две версии demo.

## Воспроизведение

```bash
export PYTHONPATH="$PWD"
python contracts/check_case_v1.py
python -m unittest discover -s tests/decisions
python -m unittest discover -s tests/context
python tests/cases/check_case_v1_quality.py --schema contracts/case_v1.schema.json
python tests/brief/replay_adapter_scenarios.py /tmp/k4-replay.json
python tests/cases/check_adapter_replay.py --schema contracts/case_v1.schema.json --outputs /tmp/k4-replay.json
python -m unittest discover -s tests/brief
python -m py_compile app.py panel_ui.py semantic.py cases/decisions/*.py cases/context/*.py cases/brief/*.py
```

`jsonschema` нужен на стенде, не добавляем production dependency автоматически. Для статичного просмотра интегрированной карточки (локальная тестовая копия):

```bash
python - <<'PY'
from cases.brief.demo import build_demo
from cases.brief.render import case_card_html
from pathlib import Path
p,tokens=build_demo(attested=True)
Path('/tmp/case-v1-staging.html').write_text(case_card_html(p,tokens),encoding='utf-8')
PY
```

Маршрут `/editorial-case-v1-preview` работает только в локальном staging с явной переменной `ARZPULSE_CASEV1_PREVIEW=synthetic-fixture-v1`; не задавать её в рабочем сервисе. Примеры `?format=json&scenario=unverified` и `?format=html&scenario=verified`. Весь HTTP-тест использует temp fixture app + isolated DB и фиктивный пароль. Никакого нового endpoint для массового поиска/публикации.

Также 33/33 прежних целевых сценария регрессии (.112) прошли; недостающий upload_review.py восстановлен из pinned GitHub перед последней проверкой. py_compile проверен.

## Следующий шаг / блокеры production

Синтетический вертикальный срез проверен, это не доказательство работы на реальных новостях. Нужны разрешённые источниковые snapshots, адаптер существующего форумного ingest (case scoped), формально подтвержденные полномочия/игровой ID/правило на дату события, локальный аналитический workflow для нового кейса. K2 синтетический и не имеет живых connectors. Проверить K4 semantic gates на реальных разрешённых материалах и контрольном наборе; независимо подтвердить роль, не переносить fixture attestation в реальность; не передавать сырые тела в модель. Текущий ограниченный VPS helper whitelist не включает новые `cases/`, `contracts/`; нельзя изменять whitelist или копировать через обход. Рабочая конфигурация не изменялась. Откат на ветке: удалить staging preview patch/revert коммит (storage в fixture only, новых migration на VPS нет).

Следом C0–C1: устойчивые SignalV1/EventV1, hyst/current revision и hype history, короткие сигналы до threshold. C2: починка сборки semantic.py/общего бюджета и политика архивов **до новой работы с ИИ**. Никаких внешних/платных тестов до согласования. 

# Master Roadmap · P06–P09 / R0

25.12.2026 UTC+04, 01:08–01:13. База 0a8e4249d878ff3739562235bc8088eefaa06a7d; Linux, Python 3.12.16, SQLite 3.55.0. Только локальные искусственные fixtures, $0, без provider calls, VPS/deploy/model/публикаций.

## P06 — исходная производительность

`PYTHONPATH=$PWD python3 tests/performance/bench_history.py --repeats 5 --output /tmp/arz-p06-result.json`. Реальная логика app, SQLite, `editorial_newsdesk_read` → `editorial_newsdesk_html`, отдельно открытие каждого `editorial_brief` → HTML. Фиксированные часы app и panel, отдельные временные БД для 6 комбинаций. Внешняя сеть заблокирована. SQL trace counts читающих statements и всего, first call после подготовленной DB (не настоящий холодный OS cache), пять повторов. Не browser FPS и не VPS. [Полный JSON](MASTER-ROADMAP-P06-BENCHMARK.json).

| Дел в fixture | Постов на дело | Список p50/p95 мс | SQL read списка | Пакет отдельных историй p50/p95 мс | SQL read пакета | Суммарные HTML bytes | После смены extractor p95 истории, мс | Новых наблюдений |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 2.979/3.925 | 25 | 1.6/2.061 | 21 | 12365 | 2.14 | 1 |
| 1 | 10 | 2.383/3.23 | 31 | 2.109/3.843 | 40 | 21231 | 2.407 | 10 |
| 1 | 50 | 2.875/3.601 | 71 | 3.176/3.405 | 120 | 33604 | 5.221 | 50 |
| 20 | 1 | 4.016/4.819 | 139 | 41.485/56.747 | 420 | 248972 | 47.977 | 20 |
| 20 | 10 | 5.91/7.856 | 259 | 46.52/57.456 | 800 | 424886 | 52.036 | 200 |
| 20 | 50 | 17.808/19.128 | 1059 | 77.726/101.026 | 2400 | 672346 | 103.685 | 1000 |

На 20 дел фактически список показывает 10 (лимит текущей выдачи). Пакет историй — 20 отдельных чтений и рендеров, не количество строк одной страницы: подтвердить новый page contract в P40–P49. В 20×50 на входе 1000 текущих наблюдений, при имитации смены версии extractor создаются 1000 новых токенов, всего 2000 retained; повтор той же версии 0 новых. В других комбинациях то же пропорциональное поведение. Измерена зависимость нагрузки: 1059 SQL read списка и 2400 для пакета историй в 20×50; это существенный N+1, сохранить baseline для оптимизации. p95 списка ~19.1 ms, пакета ~101 ms на этом стенде; нельзя обещать те же цифры под нагрузкой VPS, на большом историческом архиве или в браузере.

## P07 — reproducible runtime / budget

Существующий canonical `research/model-eval/build_runtime.py`: `--check` PASS, два отдельных `--output` совпадают с текущим semantic.py байт в байт: 65107 bytes, 39 definitions, SHA256 `20d3b5285f5ebbe6ec0a59e40b9500ba59471681a493f706443464a9052c354c`. `python tests/runtime/check_runtime.py --root "$PWD"` 9/9 global budget scenarios, 0 network / $0. 35/35 storage tests; ledger сценарии PASS (pending, cap time/unknown, overrun, restart, duplicate). Production storage/retention не заменены.

Новый regression до правки: 3 изменения фрагментов story caps (benchmark, shadow daily, shadow lifetime) ошибочно принимались генератором, не только первые 3 общих cap. Добавили fail-closed проверку всех 6 фиксированных cap (1 000 000, 50 000, 200 000, 20 000, 15 000, 50 000 micro). После: 5/5 runtime tests, включая 3 новые subtests; generated semantic.py не менялся. Реальные тарифы/списания не пересчитывались, дорогие маршруты не включены.

## P08 — blind split

`quality/holdout.py`, две отдельные synthetic fixture выборки (inputs/labels), [label commitment](MASTER-ROADMAP-P08-MANIFEST.json). CLI:
```
PYTHONPATH=$PWD python -m quality.holdout --inputs tests/fixtures/holdout_inputs.json --labels tests/fixtures/holdout_labels.json --cutoff 1798050000 --output-dir /tmp/new-p08
```
Новый каталог, отдельно train/holdout observations, reviewer labels и хеш-коммитменты; алгоритму передавать только *-input.json. Строгий whitelist, поля prediction/rank, gold и подсказки конкурента не попадают в blind observations. Проверены temporal split и отсутствие пересечения групп истинных событий/происхождения, повтор в обратном порядке, изменение label digest при неизменном input. Train 4, holdout 10, в holdout 6 известных событий, 3 положительные и 33 отрицательные пары, 1 unknown, 5 origin groups. 5 новых тестов; quality 92/92. Недостаточно для критериев реальной точности, разметка искусственная и не является независимой живой разметкой. Не обрабатывать настоящие материалы без разрешения. P55/P58 потребуют отдельный отложенный материал.

## P09 — R0 локально

Три ранее известные ошибки regression scripts воспроизведены и сведены к отставанию fixtures, без изменения алгоритма ради зелёного теста:
1. `test_forum_details.py`: исходный ответ был только text и без is_closed; новая фикстура содержит обе формы и согласованный статус, существующая проверка recognized evidence, source link и revision сохранены. Даты относительно controlled run вместо устаревших констант.
2. `test_forum_completion_order.py`: старый «agreement» требовался при отсутствии HTML; добавлено независимое представление того же поста, сохранён отсутствующий original timestamp, нет выдуманной даты.
3. `test_forum_detail_triage.py`: старый глобальный порядок prior age не соответствовал существующему weighted starts fairness. Проверены отдельно fresh lane, explicit oldest lane, ожидание/пауза/устаревшая ревизия, 429. Не меняли scheduler. Все три PASS.
 
Финальная Linux матрица: compile PASS; 52 decisions, 42 context, 11 brief, 92 quality, 31 signals, 43 events, 7 replay, 7 fixtures, 5 runtime, 35 storage = **325/325 unittest** без пропусков. 19 отдельных скриптов PASS, в т.ч. 4 panel compact + 3 lead view; 9 structural, 42 packet quality, 13 K4, 12 C1 replay PASS. Два benchmark прогона и два сборочных файла; результаты не суммировать как оценку точности. Локальная воспроизводимость R0 достигнута в пределах зафиксированных задач P00–P09.

Открыто: ADMIN2 offline, текущий VPS SHA/флаги, реальное ретро, свежие данные и независимые метки недоступны; не означает завершённую live-проверку. Browser визуальные проверки и полноценная панель P40–49 впереди. Переигрывание 7 эталонов через реальные адаптеры относится к P10–P57; пока проверена воспроизводимость входов. Новый conflict marker P04 требует отдельной staging/production проверки совместимой миграции и нагрузки (P60+). Платные модели и публикация запрещены без следующего отдельного согласования.

Следующий P10: классификация роли и предмета решения, словарь 8.2, сначала отрицательные тесты и сравнить существующий извлекатель; затем P11 normalization, P12 current timeline, P13 norm version, далее оговорённые зависимости. Не повторять зелёные P00–P09.

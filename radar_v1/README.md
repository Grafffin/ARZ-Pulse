# C1 — устойчивый радар V1, синтетический стенд

24.12.2026, 12:54–13:00 UTC+04. Base `f9334d03ae88c4e72321c9e6f0952315cf43dd18`. A1/B1/Q1 реализованы параллельно, координатор собрал C1. **Только offline fixture, production 0.13.112 не изменяли, $0**. Signal source IDs, evidence, names and times are fictional. No real-world identities, profile lookup, private data or media. Пользовательский сервис мониторинга не тронут.

## Реализация

- A1 [`signals/`](../signals/README.md): fixed now, текущие ревизии и tombstone, окна 1h/6h/24h, distinct supplied known groups, unknown отдельно, число повторов exact hash и каналов, null vs observed zero в engagement, новизна текста и supplied hype отдельно от достоверности. Короткий сигнал учитывается до отбора; показатели не доказывают независимость или любой факт.
- B1 [`events/`](../events/README.md): устойчивый ID от первого anchor, source-native exact relationship only, полный guard scope/time/object/cap, late attested object binding только при явном документированном подтверждении, отзыв links при изменении revision, review, terminal tombstone, merge/split с journal/redirect, deterministic restart. `signals()` current incl deletion. Связь synthetic fixture объявлена входом; никакой проверки авторитета/реальной личности из этих данных. При слиянии старый ID сохраняется как withdrawn/redirect в B1 history и скрывается от текущей полки; при удалении сохраняется audit.
- Q1 независимый [`tests/replay/`](../tests/replay/README.md): 12 сценариев/20 шагов, проверка результата настоящих A1+B1 через C1, replay из пустого состояния и restart; фиксированные часы, первичное происхождение не повышает confidence.
- C1 `RadarSession` объединяет A1 windows и B1 текущие exact relations. Оповещение **только о кандидате редакционной проверки**: подтверждена fixture-связь и >=3 сигнала/2 канала за 1h либо >=5/2 за 6h, при >=2 известных группах происхождения. Ни популярность, ни score, ни republish не подтверждают факт, `confidence_score=None`, `publication_ready=false`. Десять копий одного origin — watch diffusion, не кандидат. Не назначается правило live thresholds. Общее scope activity отдельно от linked event activity. На каждое изменение сохраняются snapshot counts/окна/revision/state и candidate flag; без сырого тела. Целостность synthetic state проверяется при dump/load, B1 replay. Ошибка входа не изменяет предыдущий state. Bounded session (20k операций signal/link, 40k engagement/snapshots) отказывает при переполнении. В памяти и reference implementation; сериализация/воссоздание journal каждый step имеет стоимость, не доказана long-running production нагрузка. C2 retention обязателен перед живым использованием.
- `/editorial-radar-v1-preview` доступен только после прежней Basic auth, локальный loopback без proxy headers, явный `ARZPULSE_RADAR_V1_PREVIEW=synthetic-fixture-v1`, default 404; две карточки с реальным результатом синтетических входов. Фигурируют группы происхождения, копии, каналы, отдельная метка candidate/no alert; unknown views/reactions. Никакого чтения рабочего хранилища, сбора или модели. Это не новая рабочая вкладка production.

## Проверки (состав не суммировать с prior K4 как отдельный release total)

- A1 21/21, B1 24/24 (включая late object/replay), C1 7/7 (6 pure tests, 1 fixture HTTP с 401/404/200/403/400).
- 12/12 независимых Q1 scenarios (20 steps), **0 false-merge member pairs, 0 false-split pairs, 0 duplicate current events**, eligible synthetic research alert 1/1, p50/p90 0 seconds N=1 — время измерено fixed synthetic clock относительно eligibility, не реальная производительность/recall. Перезапуск и повтор дают одинаковый результат. При старом алгоритме те же 6 коротких синтетических публикаций «Вход не работает» классифицированы score37 (нужен ≥40), 0 radar events; новая цепочка создаёт 1 candidate при явной fixture-связи. Никакой реальный кризис или новость из этого не вытекают. Отдельно 10 однотипных копий: 1 известный origin, 9 повторов, 0 alert.
- 33/33 целевых предыдущих regression suites; 9/9 K4 integration checks; `py_compile`.

```bash
export PYTHONPATH="$PWD"
python -m unittest discover -s tests/signals
python -m unittest discover -s tests/events
python -m unittest discover -s tests/replay
python tests/replay/run_radar_v1.py /tmp/c1-replay.json
python tests/replay/check_replay.py --contracts contracts --outputs /tmp/c1-replay.json
```

## Следующее

C2: canonical runtime reproducibility, общий budget across routes и storage lifecycle under 5 GiB. Устойчивый persistent current source+revision index и retention, event link verifier, streaming real-source adapter после explicit approval; реальные sample and baseline измеряем отдельно. Существующий radar.run и live app не заменены. Новые каталоги не входят в whitelist существующего deploy-helper, не обходить его. Откат: revert код staging, состояние fixture отдельно. Автоматическое формирование подтвержденных реальных сюжетов пока не доказано. 

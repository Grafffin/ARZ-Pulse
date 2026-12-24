# P50–P59 / качество, бюджет и приёмка
25.12.2026 UTC+04, 01:47–01:51. База c961cde69f45aa9a08f20ff26c54cc15e05b26a3.
* P50: N по пяти весам 25/20/20/20/15, C — минимум существенных тезисов с пятью признаками, H с покрытием и ≥20 baseline samples; неизвестное H не 0 и не блокер для санкции. Никаких процентов истинности. Только synthetic rubric, не меняет production rank.
* P51: stable event + revision дедуп, отзыв не восстанавливает старую версию, конфликт одинаковой редакции блокирует вывод. Исправление/дедлайн выше шумной ленты, максимум 3 одного жанра при альтернативах. Actual old editorial_rank_lane vs local scorer: 20 громких однотипных материалов не вытесняют важное исправление. Тесты перестановок.
* P52/53: три local sentence plans (жалоба с атрибуцией, акция, аукцион), отдельные typed amounts/date/currency/condition and refs; каждое предложение зависит от current token. Изменение ≥3→>3 вызывает инвалидацию, ошибка валюты/отзыв/конфликт блокирует текст; результата аукциона недостаточно для владения.
* P54: канонический Worker повторно сверяет current input после cache hit (гонка исправлена), fake transport + restart cache, таймаут unknown с global halt, late response не сохраняется, лишняя сумма/другой action/чужая ссылка отклонены. semantic.py rebuilt 75b3f32e6e67787cd472e1311e0dceef080d56ff0858d4b634dd724dca62050f, 65156 bytes/39 defs, два одинаковых build. 9 budget checks, лимиты неизменны, real_cost_usd=0.
* P55: два независимых synthetic stream, disjoint refs, конкурентные копии исключены, event/stage dedup, exact dates only, пример +13 sec evidence / −4 sec draft, correction отдельно, first_loss. Реального competitor scrape или blind real benchmark не было.
* P56: private local analytics section показывает actual visible count, отдельный fixture report и явный synthetic label, denominator 0→unknown. Coverage/budget отдельный экран. Browser V-приёмка P49 ещё недоступна.
* P57: 450/450 group unittest первоначально, +2 добавленных теста T31 и fresh holdout отдельно PASS, 25 standalone scripts PASS + budget ledger PASS; 6 CLI вызовов сначала запущены без обязательных параметров, повторены правильно: 42/42 packet QA, 13/13 adapter replay, 12/12 radar replay, 9/9 canonical runtime. Ни одного платного запроса. T-матрица ниже фиксирует точное ограничение.
* P58: разрешённого исторического набора с независимой аттестацией сейчас нет. Не называть синтетический прогон реальными данными; агрегат ретро 77/40/0 исторически заблокирован до HTTP, повтор не подтверждён. P58 историческая приёмка **открыта**.
* P59: три воспроизводимых корневых причины: ранний фильтр коротких сообщений (P30), прямые цитаты ошибочно сливающие независимые события (P32), кэш, скопивший подсказку для прошлой ревизии в ходе чтения (P54). На новом 7-сигнальном synthetic срезе: legacy 5/7, miss 2, false pairs 5; candidate 7/7, miss 0, false pairs 0. 30 повторов p50/p95 legacy 0.050/0.136 ms, local shadow 1.803/2.120 ms (включает старый и новый путь), Python allocation peak 9556/114848 bytes; малый тест, не VPS. Такой прирост качества имеет цену, масштабирование измерить на P61. Каждая причина имеет отрицательный тест. Реальная R2 приёмка и новые исторические срезы остаются открыты.

## T01–T36 (локальная трассировка, а не утверждение live)
| T | Проверка | Статус |
|---|---|---|
|01| EventStore duplicate/restart + ledger | local |
|02| P17 A→B→A + stale revisions in events | local |
|03| P28 withdrawal, P53 draft stale | local |
|04| master cases 403 not deleted | local |
|05| master cases 429 persisted restart | local |
|06| retro result and stale-before/after | local |
|07| DTO missing original | local |
|08| duration conflict actual SQLite | local |
|09| decisions visible vs quoted | local |
|10| speech roles and compound statements | local |
|11| replay 4d follow-up + appeal exact | local |
|12| scope/event separation | local |
|13| holdout 5 exact/20 wrong keys | local |
|14| reused nickname no join | local |
|15| role and subject separation | local |
|16| dated authority role, period | local |
|17| rule applicability interval | local |
|18| list type/row/edition and missing | local |
|19| owned/rent/win/transferred, dedup | local |
|20| identity/asset withdrawal views | local |
|21| separate currency and bare dollar | local |
|22| comparable 2 complete snapshots, replay dedup | local |
|23| ≥3→>3 fixture | local |
|24| staged official chain, deadline | local |
|25| short, copy/origin, early 15m | local |
|26| collector failure distinct from outage | local |
|27| EventStore split, directional relation, review undo | local |
|28| queue 2 workers, lease/restart | local |
|29| global simulated reservations | local |
|30| timeout+midnight ledger | local |
|31| malicious model payload rejection | local |
|32| actual HTTP 409, stale draft persisted | local |
|33| actual HTTP 401/400 CSRF | local |
|34| escaping, long title, CSS media, actual browser unavailable | partial: visual open |
|35| migration crash/recovery | pending P60 |
|36| route flags off, fake network, old route regression | local fixture |
Ни одного production изменения, сетевой расход $0. Откат revert локальных модулей; runtime builder сохраняет канонический источник. 

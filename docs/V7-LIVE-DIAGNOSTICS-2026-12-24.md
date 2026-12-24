# V7 первые живые диагностические точки

24.12.2026 14:01:26 UTC+04. Владелец установил ранее согласованную
диагностическую команду (подключение подтверждено с ADMIN2).
Пилот запущен около 13:50, до 25.12 01:44:59 или 512 токенов.
Никаких новых paid API, внешних запросов или публикаций.

| Срез | Текущие наблюдения | Всего сохранено | Legacy факты | Shadow факты | Дополнительные | Несогласованные raw/visible |
|---|---:|---:|---:|---:|---:|---:|
| 14:01:26 | 8 | 8 | 2 | 0 | 0 | 0 / 0 |

3 исходных заявления, 5 ответов, все 8 с точной свежей датой.
Отдельные агрегаты действующего legacy reply корпуса: 75 ответов,
known_statement_family 25, other_text 25,
decision_vocabulary_unresolved 15, no_visible_text 2,
acknowledgement_like 4, very_short 4; comparison no_recognized_signal 75.
Эти 75 не равны 8 shadow наблюдениям. Shadow zero не означает,
что источник пуст или что извлечение бесполезно; sample пока мал.
Отсутствие raw/visible mismatch среди 8 означает, что с обеих
репрезентаций не удалось извлечь K1 формулировки, а не доказательство
тождества или правильности результата. Нет независимых меток и
модели не запускались. Нельзя заявлять прирост/точность.

Следующая задача: более контекстный, но осторожный локальный
extractor кандидатских фраз (грамматические формы, приветствия,
сложные предложения, процедурный ответ, упоминания доказательств),
с разделением гипотезы и факта, exact-span/dual representation.
Не заменять работающий V7 во время экспериментального замера;
перед новым production пилотом требуется отдельное согласование.

Срез 14:06:36 UTC+4: current/retained 11/11 (+3 с предыдущего),
4 исходных и 7 ответов, все recent. Legacy 3 (+1), V7 0, дополнительных 0,
raw/visible only 0, conflicts 0. Отдельный aggregate reply корпус 77:
known_statement_family 26, other_text 26, decision_vocabulary_unresolved
15, no_visible_text 2, acknowledgement_like 4, very_short 4. Cap 512,
данные продолжают поступать. Ни превосходства, ни accuracy не заявляем.

Срез 14:15:22 UTC+4: current/retained 13/13 (+2), 5 исходных и 8 ответов, все recent. Legacy 3, V7 0, дополнительных 0, raw/visible only 0, conflicts 0. Отдельный aggregate reply корпус 78: known_statement_family 26, other_text 27, decision_vocabulary_unresolved 15, no_visible_text 2, acknowledgement_like 4, very_short 4. Пока 13 наблюдений недостаточно для вывода. Сбор продолжен без изменений, V8 готов локально, не деплоился.

Срез 14:24:38 UTC+4: current/retained 15/15 (+2), 6 исходных и 9 ответов, все recent. Legacy 4 (+1), V7 0, дополнительных 0, raw/visible only 0, conflicts 0. Отдельный агрегат 79 ответов: 78 no_recognized_signal, 1 same_label; 15 unresolved vocabulary. Не смешивать legacy и V7. Ретроспективный запуск владельцу отправлен, результат пока не получен.

14:38:50 UTC+4: после отдельно разрешённой точечной правки backoff сервис active/401, V7 enabled, 19 current/retained (+4), 7 originals, 12 replies, все recent. Legacy 6, V7 0, дополнительных 0, конфликтов 0. Отдельно 81 reply summaries (80 no_recognized_signal, 1 same_label; 16 unresolved vocabulary). Пилот не заменялся, V8 не включался.

14:54:56 UTC+04: реальная read-only диагностика current/retained 25/25 (+6), 9 originals + 16 replies, все recent. Legacy facts 10, V7 facts 0, additional 0, raw_only/visible_only/conflicts 0. Отдельный legacy reply corpus 82: 81 no_recognized_signal, 1 same_label; 16 unresolved vocabulary. Сбор продолжается, но не измерено контролируемое ускорение backoff. 14:56 разработка и цикл приостановлены владельцем, VPS и прежний ограниченный V7 не менялись. Ретро: повторный запуск не подтверждён.

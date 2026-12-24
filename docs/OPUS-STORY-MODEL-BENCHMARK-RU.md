# T15 — тест понимания сюжета, 0.13.90

24.12.2026, начало 09:25 UTC+04, baseline 0.13.89.

## Модели, фактические цены и допуск
Проверены страницы OpenRouter 24.12.2026; стоимость зависит от endpoint. Все три получают одинаковый фиксированный input, не private source/DB, не пользовательские файлы:
- [GLM 5.3 Flash](https://openrouter.ai/z-ai/glm-5.3-flash) на момент поиска около $0.042/$0.184 за 1M input/output; лимит маршрута $0.10/$0.35.
- [Gemini 3.1 Flash Lite](https://openrouter.ai/google/gemini-3.1-flash-lite/) $0.25/$1.50; потолок $0.30/$1.80.
- [GPT-5 Mini](https://openrouter.ai/openai/gpt-5-mini/) $0.25/$2.00; потолок $0.30/$2.20.
[Routing max_price](https://openrouter.ai/docs/guides/routing/provider-selection) — тариф за миллион токенов; require_parameters + data_collection=deny; без поисковых/внешних инструментов.
Worst-case reservations: 1450,5698,6418 microUSD = $0.013566 на все три. Отдельный жёсткий cap $0.02 на весь fixed benchmark, существующие production .05/day + .20 lifetime неизменны. 8192 UTF-8 bytes ceiling (фактически 6532), max_tokens 1800. Одна попытка на модель/версию, не повторять при timeout, unknown/overrun sticky stop. Резерв до запроса, settle actual usage.cost, JSON ошибки и длина тоже оплачиваются при известном usage. Запросы только из существующего configured service worker, не в тестах, не включать автопубликацию. При отказе/неизвестной цене следующая модель не вызывается автоматически.

## Что проверяем
10 независимых синтетических и парафразированных публичных игровых сценариев, 22 точных семантических поля: named-event clustering и хронология, x3/x4 conditions, дата без года, двусмысленные условия, конфликт цен, отсутствие доказательства наказания, ссылка без просмотра, дубли, prompt injection, условия в естественной речи, относительная дата без основания, явное исправление. Оценка exact structured claims + 11 критических ошибок, не красота JSON. Не передаём answer key модели. Реальный body ответа не хранится: score, failed fields, usage, cost, digest.
Бесплатный текущий локальный baseline на тех же входах: **19/22**, 1 критическая ошибка (не распознал условия, записанные словами; не распознал последующую явную коррекцию суммы/статуса). Это pilot, не production benchmark. Отдать модели только те классы, где она действительно лучше baseline, не оплачивать простые совпадения. Внедрение production model пока не изменено; выбирать после actual score, затем расширить holdout.
Тест: 12 suites (22 checks, bool/integer, duplicate reservation, exact cost, timeout/overrun sticky stop, no raw output, prior regression), $0 fixture. Live model attempts будут отмечены отдельно. GET /healthz/story-benchmark только localhost: score + actual usage + baseline без сырого ответа или ключа.

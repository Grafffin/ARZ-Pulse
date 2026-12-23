# ArzHub — новые предметы и изменения, 0.13.6
23.12.2026 22:56–23:00 UTC+4. $0, ARZDATA/Discord на паузе. 

## Подключение
https://arzhub.top/items/changes — отдельный неофициальный публичный источник игровых изменений. [Условия](https://arzhub.top/terms) запрещают disruptive volume и обход доступа; robots.txt на проверке допускает конкретный публичный index path, Content-Signal search=yes, ai-train=no, use=reference. Сохраняем только reference metadata (дата и нормализованные количества категорий изменений, canonical URL); не загружаем страницы всех предметов, изображения, API, не отправляем источник в ML/AI. Один index GET раз в 6 часов (4/сутки) + robots раз в сутки; остановка при robots denial/403/429 по существующему worker. Важно: дата фиксации файлов/выгрузки может отличаться от времени реального игрового релиза, данные фан-сайта не первичный источник.

## Фактическая проверка
Обычный GET robots + index, HTTP 200, 262316 bytes HTML. 7 уникальных дат. 23.12.2026 — новые предметы 15, stat/property changes 4, description changes 17 по собственной сводке ArzHub. Источник: https://arzhub.top/items/changes/2026-12-23. Parser принимает только same-host /items/changes/YYYY-MM-DD, валидную дату, заголовок и ближайший summary с количествами; не сохраняет item IDs/тела страниц и произвольные ссылки. Фикстура с реального index: 7/7 дат; invalid host/date/HTML rejected, canonical UI links, все прежние тесты pass (forum, external, rutube, video, memory, collector/media, radar epoch).

## Production
DEPLOYED dev f964c6378d114ee9500973e1527e5d14ac4c03f1, backup release-8jlgv83n, active, auth panel401, health0.13.6. SHA256 app.py edc6df8efdb56d3d3a12865f8c786229836ef57d5fbaed5ca10acec69673a2c0; panel_ui.py 70c98b562f22d44fca54c548752c39c7af9ec8f4b181a67002c2e2e60d728417. Остальные модули прежние. Реальный source arzhub.changes enabled1, OK, count7. Existing 25+18 official, 19+9 Rutube, TG125/128 poll OK, video28, media62 done/pending0/failed0. RAM cgroup 512917504 bytes (~489 MiB), hard limit2GiB, OOM0, normal.

Отдельно live health подтверждает **forum_key_configured=true**, 11 форумных источников ещё disabled на момент первого замера, владелец уведомлен включить Drake. Ключ не читался, не переносился в Git. Проверять последующее состояние реального цикла.

## Следующее
Новые бесплатные провайдеры: VK, Twitch и YouTube official APIs требуют собственных приложений/токенов. Подготовить минимальные read-only connectors с отдельным бюджетом/политикой хранения; не обходить барьеры. Добавить reference linking официальной источниковой новости и неофициальной сводки, но считать независимыми только доказательно независимые источники; этап глубокой редакции по knowledge roadmap после достижения охвата.

# Форумный адаптер 0.13.5 — Drake
23.12.2026 22:48–22:55 UTC+4. Production module deployed, credentials absent, forum sources disabled until owner configures. API read-only, $0. ARZDATA и Discord не трогали.

## Реальный тест API
По официальным docs ArizonaAI, read-only с предоставленным ранее владельцем ключом, без генерации/чата, без вывода ключа или сырых текстов. /user/limits: per_day50, per_minute5, remaining day49, minute5. Владелец ранее сообщал о безлимите форума, но общий лимит остаётся видимым; отдельные forum-specific limits не документированы, не проводить стресс-тесты. 
Три проверенных запроса с интервалом 15с: forum/category/3767/threads/details?page=1 HTTP200 21 строка, 20 аукционных тем; forum/search/threads query «Аукцион завершен» scope3767 search_type=post HTTP200 20 результатов, 20 явных winner-labels, 10 сумм; forum/category/3630/threads/details?page=1 HTTP200 26 строк, 25 после фильтра. Вторая категория не означает все жалобы на сервере. Итоги поиска — кандидаты с ссылкой на пост, не официально проверенная продажа. Содержимое body API ранее ошибалось (подпись вместо результата), поэтому не использовать его для вердиктов. Точные значения неполного сниппета не угадывать.

## Production
11 выключенных источников: 9 публичных категорий жалоб/опровержений Drake, торговая категория 3767 и результаты поиска. Адаптер читает только документированные GET, bearer из защищенного server file mode0600 owner arzpulse, фиксированные endpoints, без redirects, limit1MiB/25s, не сохраняет raw body, личные профили или полные жалобы. Сохраняет id, title, публичную ссылку, дата последней активности, prefix/закрыто, явно непроверенный статус. Ссылки на аукционный результат с post ID, поля если явно присутствуют. Первый снимок — baseline, обновления dedup/revisions. Поллинг 8h каждый источник (33/сутки + примерно3 проверки квоты); общий локальный rolling hard budget 40 API calls/24h, минимум 15 секунд между попытками, проверка remaining отдельно, глобальная пауза 429/error, 401/403 отключает только forum. Это предохранитель, а не утверждение о реальной квоте поставщика. Не перебирать неизвестные ID и не пытаться обходить форумную защиту.

Панель «Внешние»: статус ключа (не значение), счетчик за24h, «Включить Drake» / «Пауза форума», отдельные включатели, canonical links. Авторизованные HTTP fixtures, проверки отклоненного ключа с небезопасными правами, 40 calls/24h, 15s, quota first, 403/429 global, valid/invalid links, source counts, CSRF pass. Все предыдущие collector/media/external/video/memory/radar tests pass. 
Выложено dev 69112d10322001cc441e9228405c74346ca8be27 через deploy gateway. Backup release-lixpl9sm. app.py SHA256 8f68294d519e5dfa8f205485b0f137806548c8a7954d1303d19a406bb83e6ef5, panel_ui.py 5f038f5069c04f42552383823deb1a8742cc9617a0dba2bfba05568d8419c843. Active, panel 401, health0.13.5, 11 forum disabled/rightly missing key, forum_calls_24h0. Existing sources 43 official +28 Rutube, TG125/128, mediadone59/pending0/failed0, RAM cgroup 510086131 B (~486 MiB) limit2GiB, OOM0 normal. Реальные данные тестировали отдельно, не считать форумный сбор уже запущенным на VPS.

## Активация (один раз владелец/root)
Не передавать ключ в чат, Git, строку команды. В root терминале:
```bash
read -rsp 'ArizonaAI API key: ' AZKEY; echo
if [[ "$AZKEY" =~ ^[A-Za-z0-9_-]{20,128}$ ]]; then
  t=$(mktemp /opt/arzpulse/data/.forum-key.XXXXXX)
  printf '%s\n' "$AZKEY" > "$t"
  chown arzpulse:"$(id -gn arzpulse)" "$t"
  chmod 600 "$t"
  mv -T "$t" /opt/arzpulse/data/forum-api.key
  echo FORUM_KEY_READY
else
  echo INVALID_KEY
fi
unset AZKEY t
```
Ключ вводится скрыто; затем в панели «Внешние» нажать «Включить Drake». Не нужно перезапускать службу. Проверить реальные counts/last_success и бюджет через /healthz. Если ключ менять — выполнить ту же команду с новым, отозвать старый у поставщика. Не выводить/читать файл ключа без необходимости.

## Следующие задачи
Подтвердить точные forum rate limits и полноту pagination, мониторинг результатов двух поисковых фраз, выявление missing-signature и ручную проверку verdicts; после качественного Drake расширить по карте 32 корня и подтвержденным категориям. Отдельно остальные площадки (VK/Twitch/YouTube official free APIs) и дальнейшая локальная обработка контента. По готовности перейти к доказательной базе знаний по docs/EDITORIAL-KNOWLEDGE-ROADMAP-RU.md.

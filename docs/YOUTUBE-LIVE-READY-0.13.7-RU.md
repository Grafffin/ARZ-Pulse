# YouTube — приоритетные каналы, 0.13.7
23.12.2026 23:02–23:07 UTC+4. Владелец сделал YouTube приоритетом над RUTUBE. Не расширяли RUTUBE (2 прежних остаются), ARZDATA/Discord paused. $0.

## Реализовано
- 23 предварительно активных/свежих канала с известными UC IDs из research/youtube-monitor-candidates.json. ID кандидатов не равно API-проверенная идентичность; при первом чтении channels.list подтверждает ID и реальный uploads playlist. Не включали Rex? из-за неуверенной идентичности, 7 неразрешенных handle и архивные/неопределенные каналы до отдельной проверки. 
- Official YouTube Data API channels.list(contentDetails) → playlistItems.list (max50) → videos.list (snippet/status). Validate requested IDs, owner channel, public status, canonical links; отбросить явно другую игру; flags «Аризона»/«Проверить игру», upcoming/live отдельно. Без search.list, скачивания роликов, платных моделей и передачи материалов в AI. Fixed HTTPS base, x-goog-api-key header, key mode0600 owner service, no redirects, 1MiB/15s. Резерв 3 read calls на каждый канал: 23*24*3=1656 units/сутки по стандарту 1 unit/read, наш предел 2500 rolling units/24h; HTTP401/403/429 global 6h pause; реальная квота зависит от проекта.
- Отдельный `data/youtube-cache.db`, не primary pulse.db и не его автоматическая резервная копия. Только публичные metadata и связанные редакторские статусы/заметки, очищаются/обновляются максимум за 28 дней, TTL filter при чтении, clear on missing/private in requested IDs, periodic purge every hour and on init, SQLite secure_delete/WAL checkpoint. Не забирать удаленные/закрытые ролики и не экспортировать API data в долгосрочную историю. Если ролик выходит за recent50, ранее сохраненная карточка очистится до 30 дней. Пользовательские заметки и разметка этой карточки тоже удаляются с истекшими метаданными, независимые редакционные факты отдельно по будущей knowledge schema и правам. Это техническая реализация retention, не юридическая гарантия соблюдения всех правил YouTube; до долгосрочного/коммерческого использования проверить условия и privacy notice.
- Кнопки «Включить YouTube» и «Пауза YouTube», individual toggles, статус ключа/budget, каналы disabled при отсутствии ключа. Общая видеолента объединяет только актуальные записи через SQLite read views, импорт разметки поддерживает YouTube разрешенного материала без копирования в основной DB.

## Проверки
Все регрессии (test_youtube_live.py, external, forum, video_review, arzhub, rutube, memory, collector/media, radar epoch, py_compile). Fixture API: подтверждение channel/id, публикации private исключены, отдельный cache не сохраняет API records в pulse.db, dedup/TTL/missing/deletion, 2499 reserved units cap, auth HTTP /?page=video /external /healthz и ключ не выводится. Ранее standalone pilot 6 tests. Реальный Data API пока не вызывали без пользовательского Google ключа. Не выдавать fixture за живые данные.

Production 0.13.7 deployed dev 1a5fca3a024d295240d81e2ece9a51ead6aec1a8, active, auth panel401, backup release-nhty2nw5; SHA256 app.py 3c33c244966f58f3b67e3c17f21eef88b9e08c3cff2e2fb36a5aaa7f0678f4d4; panel_ui.py 53f6085cbb77705928da3f0f9af45630cd71d6325f8d88fbebd2af95faacd155. Health: 39 external specs, 23 youtube/0 enabled, forum11/0 enabled, forum_key_configured=true, youtube_key_configured=false. Existing 78 external records + TG125/128; RUTUBE video28; mediadone70/failed0/pending0; cgroup used513695744 B (~490 MiB), hard2GiB, OOM0. No video downloads.

## Включение
Google Cloud Console https://console.cloud.google.com/apis/library/youtube.googleapis.com — enable YouTube Data API v3, Credentials → API key, ограничить только API v3 и IP VPS при возможности. Не передавать ключ в чат / git / command line.
В root терминале, если файла ещё нет:
```bash
install -m 600 -o arzpulse -g "$(id -gn arzpulse)" /dev/null /opt/arzpulse/data/youtube-api.key
nano /opt/arzpulse/data/youtube-api.key
```
Ввести ключ, сохранить Ctrl+O Enter, выйти Ctrl+X; проверить owner/mode через chown/chmod, не cat. Панель «Внешние» → «Включить YouTube». Проверить health actual key bool, successful channels/counts and quota. Ключ ArizonaAI уже установлен, но Drake всё ещё выключен — владелец уведомлен включить. Не ставить платный тариф.

Источники: [YouTube API overview](https://developers.google.com/youtube/data/getting-started), [Sample requests](https://developers.google.com/youtube/data/sample_requests), [Google API keys](https://docs.cloud.google.com/docs/authentication/api-keys-use), [Developer policies](https://developers.google.com/youtube/terms/developer-policies).

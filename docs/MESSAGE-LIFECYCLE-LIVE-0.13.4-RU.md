# Жизненный цикл Telegram — 0.13.4
23.12.2026 22:42–22:48 UTC+4. Выложено, live health подтвержден. ARZDATA и Discord на паузе, API-расход $0.

## Исправления
- MessageEdited для известных peer, в т.ч. до завершения refresh: новая версия обновляет горячую запись в SQLite, повышает revision, сохраняет edit_ts, media identity. Повторы и запоздавшие старые версии не перетирают актуальную; неоднозначные правки с одинаковым timestamp консервативно не принимаются без дальнейшей сверки. Правка ранее архивированной записи не воскресит её в горячей ленте. В ленте badge версии.
- MessageDeleted: только если Telegram передал известный chat_id; не угадывать чат по ID. Точка удаления хранится в lifecycle/seen, запись удаляется из горячих сообщений, attachments/media_jobs/radar/embeddings и соответствующих групп; повторная доставка не воскресит. Архивные предыдущие версии/бэкапы не перезаписывались, физические файлы прежних вложений не уничтожались. /media/ выдаёт только файлы, имеющие актуальную горячую ссылку. Shared media не удаляется по одному сообщению.
- Media generation предотвращает позднее завершение старой загрузки при замене изображения; caption edit не перезагружает известное неизменное фото. Ранее неизвестная связь медиа сверяется консервативно. Редактирование, замеченное при уже необходимом get_messages для медиа, применяется до скачивания.
- radar_epoch не позволяет фоновому анализу пересоздать устаревшую группу после правки/удаления. Текущий алгоритм event.id всё ещё зависит от лидера; устойчивый ID отдельная задача. Удаление одной группы не уничтожает независимые группы. Новые поля counter в healthz.

## Ограничения
Telegram не гарантирует доставку всех MessageDeleted; подписанные каналы могут присылать events, polling-only публичные источники нужно отдельно дешево сверять по последним ID. Не считать пустое или недоступное API доказательством удаления. Архивная правка, одно-секундные неоднозначные правки и missed events требуют отдельной reconciliation/retention policy. Только публичные данные с допустимыми правами. [Документация Telethon](https://docs.telethon.dev/en/stable/modules/events.html).

## Тесты
py_compile; test_media_queue.py (новые проверки: caption и image separation, дубликат, out-of-order, in-flight stale download, tombstone и отсутствие восстановления, неизвестный peer), test_radar_epoch.py (конкурентное удаление во время semantic inference), test_collector_queue.py, test_memory.py, test_external.py, test_rutube.py, test_video_review.py. Пройдены все офлайн. Не отправляли и не удаляли реальные сообщения ради эксперимента. Реальных входящих edit/delete событий пока 0/0 в момент проверки, поэтому фактическая доставка этих событий Telegram ещё не доказана.

## Production
DEPLOYED dev 8647eabda711c87fb73ff256730d1c440d26991c, backup release-kb4etowp, active, auth panel 401, version0.13.4. SHA256: app.py d3726e98315d7c29c7f925bbc404465e52e5fb032cfd7900f5671ce3e89fbbe4, panel_ui.py dba2c6897e7f723f62e4af18816843dd5b1bfca4efd102b53855cb727036a4de, radar.py c4b2ae32b3cba4e12c34dff5b60eca4197a26575fa3bd664fc5c3eb7da7c5b76. OCR/semantic unchanged.
Two local health probes: official docs refetch 304 success counts25+18, RUTUBE 19+9, TG125/128 poll OK, media pending1→0, done52→53, failed0. MemoryMax=2147483648 independently verified (2GiB), MemoryCurrent=527794176 B (~503MiB), peak587599872 (~560MiB), OOM0, state normal, host available~4.54GiB, disk free~16.4GiB.

## Дальше
Сверка recent messages только ограниченным бюджетом и без ошибочных tombstones; подключение остальных источников, особенно форум через ArizonaAI. Новая задача владельца 22:44 по редакционной базе знаний зафиксирована в docs/EDITORIAL-KNOWLEDGE-ROADMAP-RU.md; сначала довести сбор, затем вертикальный пилот доказательных claims/event timelines с локальным анализом и без платных моделей.

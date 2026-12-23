# ARZ Pulse — дополнительные площадки: Kick, ОК, MAX
23.12.2026 19:09–19:12 UTC+4. Каталог 436, четыре записи по этим площадкам; рынок MAX отключен. Рабочий код не изменен, автоматический сбор не запущен, $0.

## Kick: исправление маршрута и проверка
Единственный источник: https://kick.com/marasshakur. В этой же editorial network уже 4 альтернативы (Twitch, YouTube, VK, Telegram), это не доказательство их одинакового контента. По актуальному [Swagger](https://api.kick.com/swagger/doc.yaml) и [changelog](https://github.com/KickEngineering/KickDevDocs/blob/main/changelog.md):
- Получение своего app token через client credentials; официальный [OAuth guide](https://github.com/KickEngineering/KickDevDocs/blob/main/getting-started/generating-tokens-oauth2-flow.md). 17.12 изменены требования к redirect_uri и revoke; не использовать старые примеры обновления/отзыва.
- GET /public/v1/channels?slug=marasshakur, идентификатор broadcaster_user_id; до 50 slug за запрос.
- GET /public/v1/users/livestreams?user_id=<ID> (массив до 100 ID). Это нужный маршрут для списка известных вещателей; старый /public/v1/livestreams помечен deprecated. /public/v2/livestreams нужен для категорий и курсора, не сканировать все эфиры ради одного автора.
- Выбрать минимальные поля: ID эфира, заголовок, время начала, категория, ссылка канала, агрегат числа зрителей; не собирать донаты, личные профили, чат и списки подписчиков. Документированное API не включает подходящего общего списка архивных видео/клипов в проверенном Swagger. Не заявлять VOD-парсер готовым.
- Первое подключение: интервал 10 мин = 144 периодических вызова/сутки на один канал; реальные лимиты аккаунта неизвестны, 429/403 требуют остановки или provider-directed backoff. Не создавать публичный endpoint для текущей локальной панели.
- В перспективе [Events](https://github.com/KickEngineering/KickDevDocs/blob/main/events/introduction.md) и [livestream.status.updated](https://github.com/KickEngineering/KickDevDocs/blob/main/events/event-types.md) могут убрать polling, поддерживают app token для известных ID. Требуется публичный приемник webhook, подтверждение прав; [подпись уведомления](https://github.com/KickEngineering/KickDevDocs/blob/main/events/webhook-security.md), дедуп по ID сообщения, timestamp + raw JSON, проверка ключа. При длительной неуспешной обработке подписка снимается. Сейчас не подписываемся. Периодическая сверка нужна даже при webhook.
- Подтверждение технического доступа 23.12: два обычных публичных read-only GET без credentials из облака: /public/v1/channels?slug=marasshakur — HTTP 403 JSON; /public/v1/public-key — HTTP 403 JSON. Причина не установлена, не повторять с подменой клиента/маршрута. Авторизованный live test еще не был выполнен. Условия [Kick Dev Terms](https://dev.kick.com/terms-of-service), официальный embed для эфира, не извлекать аудио из плеера; видеорадар только по разрешенному контенту.

## ОК
Единственная группа: https://ok.ru/group/70000045194771 (Pakemaker), есть VK и YouTube той же сети, Discord на паузе. Интеграцию ради одной группы лучше отложить.
- [group.getInfo](https://apiok.ru/dev/methods/rest/group/group.getInfo) с uids=70000045194771 и выбранными полями; move_to_top=false, внешний app требует сессию.
- [stream.getMemberGroupsFeed](https://apiok.ru/dev/methods/rest/stream/stream.getMemberGroupsFeed) имеет count, anchor и фильтры patterns/fields, сессия + VALUABLE_ACCESS обязательны; прямого group_id в методе нет. Не обещать получение стенки любой группы. Вступление или выдачу прав не выполняли.
- [mediatopic.getByIds](https://new.apiok.ru/dev/methods/rest/mediatopic/mediatopic.getByIds) читает известные IDs при той же сессии; не обнаруживает новые записи сам по себе.
- [API signing](https://apiok.ru/en/dev/methods/): application_key, sig, session; хранение секретов только в защищенной конфигурации. Авторизованного live test не было. Дешевле использовать текущие VK/YT и проверять OK вручную. При появлении значительного числа уникальных источников повторить оценку.

## MAX
Оба источника (arz_bariga, arz_lavka) — рынок, не запускать по текущему market filter. Есть связанные Telegram/VK группы. Методы Bot API требуют разрешения администрации для каналов; новые запросы и боты не нужны. Не меняем их статус.

Поправлена единая [карта методов](../research/source-collection-methods.json), исходный master не тронут. Следующий этап: оценить оставшиеся публичные сайты/справочники как новостные источники (без ARZDATA), либо новый код приложения если появится. 

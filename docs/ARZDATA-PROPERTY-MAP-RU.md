# ARZDATA — игровой объект как дополнительный источник

25.12.2026 12:17 UTC+04 владелец заново разрешил ARZDATA **только публичную карту недвижимости** и почасовое наблюдение. Остальные задачи ARZDATA не возобновлены. [Карта](https://arzdata.com/map), [API docs](https://arzdata.com/api/docs), [статус данных](https://arzdata.com/status). API docs не документирует карту недвижимости; robots.txt разрешает публичный /map, блокирует /api/ кроме /api/docs. Не обращаемся к скрытым API, не используем ключ или браузерную авторизацию. Карта явно сообщает, что данные обновляются ежедневно и сайт неофициальный; конечная ставка аукциона не отображается. 

Фактический HTTP 200: один HTML на сервер, 430719 bytes Space, 436639 bytes Drake, без ETag/Last-Modified в проверенных ответах; безопасно извлекаем JSON literal окна ARZ_MAP_PAGE RE.data и btypes без выполнения JS. 33 серверных номера Phoenix=1 ... Drake=31, Space=32, Home=33. Игровой номер `n` не равен внутреннему `id` источника; ключ (server,kind,game_no). Fields n/id/nm/t/x/y/o/st, type labels from btypes. Другие поля цены/аукционов не трактуем без документации о семантике. Дом нельзя сопоставлять по номеру на разных серверах. Бизнес №226 и №228 имели совпадающие тип/координаты на Space и Drake, разные игровые владельцы и внутренние ID. №227 **не отображается на обеих картах**, поэтому исторический аукцион бизнес №227 не подтверждён ARZDATA, пропуск не доказывает отсутствие объекта. Нельзя переносить владельца с другого сервера, выводить реальную личность или называть цену продажи по одному снимку.

## Реализация
ops/arzdata_map.py: parse literal, точный server check, bounded response 2 MB, per-object change-only store, initial baseline not ownership change, observation time отдельно от source_updated_label, не считать неполную выгрузку удалением. При 20% падении объёма quarantine, пропавший из полноценного снимка объект помечается not_listed (не факт удаления). 403/429 persistent backoff, Retry-After, 8 GB free disk reserve, отдельная DB cap 256 MB. 33 проверки распределены примерно каждые 109 с, каждый сервер раз в час, один request slot ≥55 секунд, без повторов при unchanged hash. Первые Space и Drake. При daily upstream сохраняется тот же снимок, не новый инфоповод.

3/3 offline тестов parser, scope, initial baseline, dedup, owner change, partial/cooldown. ops/arzdata_map_evidence.py и отдельные fixture tests — квалификация exact scoped lookup, static-business-only cross-server types/coordinates с неизвестными при конфликте, no-sale/no-past-owner verification. Будущая интеграция в основной CaseV1 после FloodWait и согласования deployment; пока evidence доступно через отдельный read-only lookup внутри текущего исследовательского workflow.

## Live sidecar VPS (12:24–12:26 UTC+04)
Скрипт SHA dbb8d62dcdc3c9a5b7b1e049824f124e612294413b156cdde5be715ada75a913, отдельная директория под непривилегированным arzpulse-deploy, map.db 0600. Успешный первый запрос Space: 352 businesses + 1877 houses = 2229 baseline records, 0 owner changes, source label 25.12 11:18, observed 1798187044. Проверенный lookup business 227: state not_listed, absence_is_proof=false.

Системный cron выключен, user systemd Linger=no; чужие сервисы и права не менялись. Запущен ограниченный фоновый nohup loop run-hourly.sh под тем же deploy user, single instance flock, проверяет due раз в минуту, пишет только последний статус/ошибку, no unbounded log. После отключения SSH процесс проверен: активен. При reboot процесс может остановиться, поэтому существующая проектная automation проверяет состояние и поднимает только тот же проверенный loop при необходимости, если владелец не остановил. Не restart основного ARZ Pulse/TG. Если карта возвращает denial/429, не обходить, ждать persisted pause. Для запрета дальнейших запросов — создать STOP в каталоге collector (обычная пользовательская запись), или команда владельца остановиться; фоновый процесс выйдет на следующем цикле.

Статус/lookup доступны существующему deploy SSH без root:
```bash
python3 -I "$HOME/arzdata-map-v1/arzdata_map.py" "$HOME/arzdata-map-v1/map.db" status
python3 -I "$HOME/arzdata-map-v1/arzdata_map.py" "$HOME/arzdata-map-v1/map.db" lookup --server 32 --kind business --number 227
```
На момент первой проверки 1/33, 32 pending; не утверждать, что полный sweep готов. Основной service и runtime не изменены. 

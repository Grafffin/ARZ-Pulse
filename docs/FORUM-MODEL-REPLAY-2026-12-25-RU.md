# Сравнительный тест реальных дешёвых моделей (старые данные)

Владелец 25.12 12:11 разрешил общий максимум $0.50 на тесты. Сохранение прежней границы: без новых запросов к источникам, без TG-материалов/производных benchmark содержимого в модели, без публикации и изменений основной production DB. OpenRouter key уже configured на VPS; ключ не передаётся агенту и не выводится. 

Выборка: 20 типизированных публичных форумных материалов из сохранённого отчёта 09:00 + 331 независимая публичная метадата из существующей БД, first_seen и last_seen не позднее snapshot 1798180590; без новых запросов, имена с underscore заменены, явные личные контакты/секреты исключены, наружу идут opaque ID без URL. Среди метаданных: forum recent 150, historical 40; video recent 73, historical 30; official unknown 38. Стратифицированный детерминированный отбор, не подгонка результатов. Источники доступны локально в refs; не отправляются модели. SHA входа ce7fe9f932d2977d352a806615189c5d4370e1c05a606b33a5bf5cf53493fde6. 

Модели: deepseek/deepseek-v4.1-flash-1214 и z-ai/glm-5.3-flash. По 8 batch (20 typed + 7 metadata) = 16 запросов. Preview на VPS: 351 запись, максимальный input messages 15775 байт, planned reserve 86400 micro ($0.0864), общий hard cap 500000 micro. Provider max_price (USD/M prompt <=0.10, completion DeepSeek <=0.80, GLM <=0.40), max_tokens=5000, no tools, no fallback, deny data collection. Проверка global budget на каждом вызове; local reserve до запроса; usage.cost; unknown charge сохраняется, не повторяется. Пробный набор 351 записи не означает 351 новость. Model outputs — лиды для редактора, не подтверждение. Проверки идентификаторов, ссылок, даты, старого события, publication_ready=false. Свободный текст — ручной QA; полноценный фактчек не подменять моделью. 

## Запуск и ограничения доступа
Действующий sudo-helper разрешает status/deploy или fixed read-only metadata export, не чтение ключа и не проведение API-теста. Не использовать его для выполнения произвольного кода/расширения своих привилегий. Runner уже staged в домашней папке arzpulse-deploy, SHA 798da8817bbff68d0c6478efd6c4617d7d7620f64e9ced10a7219bc412909d49, синтаксис OK; root один раз устанавливает точную ограниченную команду (без общего sudo/root). Dataset immutable root-owned копия с hash; служебный user arzpulse исполняет только runner и отчёт. Runner one-shot O_EXCL; повторный запуск не тратит деньги. Секрет читается внутри service account, наружу не передаётся. 

```bash
set -eu
p=/usr/local/libexec/arzpulse-forum-replay.py
d=/usr/local/share/arzpulse/forum-model-replay-expanded-20261225.json
s=/etc/sudoers.d/arzpulse-forum-replay
test ! -e "$p" && test ! -e "$d" && test ! -e "$s" && test ! -e /var/lib/arzpulse-model-replay
t=$(mktemp -d /root/arz-model-replay.XXXXXX)
cp /home/arzpulse-deploy/forum-model-replay-expanded.py.pending "$t/runner"
cp /home/arzpulse-deploy/forum-model-replay-expanded-20261225.json "$t/input"
printf '%s  %s\n' 798da8817bbff68d0c6478efd6c4617d7d7620f64e9ced10a7219bc412909d49 "$t/runner" ce7fe9f932d2977d352a806615189c5d4370e1c05a606b33a5bf5cf53493fde6 "$t/input" | sha256sum -c -
printf '%s\n' 'arzpulse-deploy ALL=(arzpulse) NOPASSWD: /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-replay.py, /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-replay.py --report' > "$t/sudoers"
chmod 0440 "$t/sudoers"; visudo -cf "$t/sudoers"
install -d -o root -g root -m 0755 /usr/local/libexec /usr/local/share/arzpulse
install -d -o arzpulse -g "$(id -gn arzpulse)" -m 0700 /var/lib/arzpulse-model-replay
install -o root -g root -m 0644 "$t/runner" "$p"
install -o root -g root -m 0644 "$t/input" "$d"
install -o root -g root -m 0440 "$t/sudoers" "$s"
visudo -c
echo ARZPULSE_MODEL_REPLAY_READY
```

После установки агент самостоятельно запускает `sudo -n -u arzpulse /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-replay.py`, затем читает фиксированный отчёт с `--report`. Отменить доступ можно удалением конкретного sudoers файла владельцем. Без установки реальных вызовов не будет. Не выдавать PREVIEW_OK за model run.

## Дополнительный настоящий кейс из старого отчёта
Space business №227, форум thread 11718610/post-62712762: source statement 24.12 18:44:23 UTC+04, observed 19:36:22, amount 500000000000 с неопределённым символом $. ForumNick 23711 опубликован 23:02:27, разница 3 ч 26 мин. Заголовок «Аукцион | Бизнес №227» не содержит «контейнеров». Сопоставление суммы/сервера/даты создаёт сильный исследовательский lead; не считать объект и валюту доказанными без точной связи. Никаких новых запросов не сделано.


## Реальный итог 25.12, 12:31–12:39 UTC+04
Scoped helper установлен, запущен через разрешённый точный sudo. Все 16 запросов завершены. status=complete_for_manual_qa, reserved=86400 micro, charged=7160 micro ($0.007160), unsettled=0. Это отдельный одноразовый ledger, учитывать его при дальнейшем общем бюджете; не запускать повторно. 351/351 schema-shaped rows от каждой модели, 0 missing/unknown IDs и невалидных refs в итоговой проверке. 351 запись просмотрена двумя моделями, не 702 уникальных новости. Production writes=0, publication_ready=false; внешних запросов к источникам для model replay не делали.

| Модель | 8 запросов, $ | Ошибки возраста metadata (331) | Ошибки возраста typed (20, ручная проверка дат) | Всего совпадений возрастных классов | investigate / routine / insufficient / context / archive / other |
|---|---:|---:|---:|---:|---|
| DeepSeek | 0.003303 | 129 | 1 | 221/351 | 70/118/31/31/95/6 |
| GLM | 0.003857 | 60 | 1 | 290/351 | 52/153/41/38/61/6 |

Совпадение lane 218/351 (62.1%), обе модели investigate 25, хотя бы одна investigate 97. Две из 25 совместных рекомендаций (M179, M189) старше 7 дней по дате публикации; остальные 23 — только исследовательские лиды, включают заголовки рутинных жалоб и видео с громкой подачей. Самостоятельный фактчек нужен даже при согласии моделей. Исторические investigate по собственному age output: 9 DeepSeek, 5 GLM. Нельзя считать структурно valid row фактически верной.

### Ручной QA реальных примеров
- F01 (14.03) — DeepSeek предложил расследовать давний аукцион, GLM архивировал. F05 (24.12, 500 млрд с неуточнённой валютой) — DeepSeek ошибочно historical/insufficient, GLM recent/investigate: нужны завершение, валюта, победитель. Факт о сумме из единичного типизированного сообщения, не продажа. F13 (10.12) — GLM recent вместо historical.
- F06 [жалоба Yava #11721273](https://forum.arizona-rp.com/threads/11721273/) — оба выделили упоминания 10 и 30 дней в одном reply. Это противоречие в извлечении или обсуждение двух сроков, не доказательство ошибочного бана. Нужен текст/роль и окончательное решение. F17 (Space, пересмотр) — GLM выделил, DeepSeek context; исход непонятен.
- M027/M046/M072: три [жалоба об отказе](https://forum.arizona-rp.com/threads/11721411/), [жалоба о некомпетентности](https://forum.arizona-rp.com/threads/11724044/), [жалоба с тегом читы](https://forum.arizona-rp.com/threads/11714569/). GLM отметил возможную серию: совпадение термина/ника Conor недостаточно для слияния. Нужны server, источники, даты, идентичный игровой объект, ответы. M056 [жалоба с тегом продажи вирт](https://forum.arizona-rp.com/threads/11719276/) — обе модели сочли значимой, пока только обвинение из заголовка. M139 [«Опровержение ловли AZ ... 768 AZ»](https://forum.arizona-rp.com/threads/11724106/): обе модели сделали lead, но это может быть рутинной опрой, не факт новости.
- YouTube: три обсуждения Arizona Classic [1](https://www.youtube.com/watch?v=OSpfMtHWvE8), [2](https://www.youtube.com/watch?v=8mEwwMw_ZFU), [3](https://www.youtube.com/watch?v=yiek__XTVq4); возможная объединённая тема, но заголовки различаются, нельзя выводить подтверждённое закрытие или дату открытия. [Сообщения о читах на рынке](https://www.youtube.com/watch?v=fMocUSDuEfY) и [о лавках](https://www.youtube.com/watch?v=ekv6eG5Aifg) интересны редакции, но требуется содержимое видео и проверка независимости; пока без скачивания и новых запросов.

**Решение:** GLM Flash предпочтительный кандидат на дешёвый семантический triage: заметно лучше по давности и выявил F05; разница цены лишь $0.000554 за 351 record. Этот тест не доказывает преимущество на фактчекинге или генерации полной новости. Даты/свежесть, server scope, source existence и типизированные факты проверять детерминированно до/после модели, не поручать модели арифметику дат. Не превращать совпадение двух моделей в факт. Следующий шаг — manual evidence review на 25 общих кандидатах и полезных разногласиях: использовать только старые доступные ответы/материалы, сверять первичные ссылки, подавать в модель содержательные пачки только после разрешённого получения; не расширять платные запросы автоматически. Подготовить простую интеграцию в редакционную очередь без production deployment. На 12:38 ARZDATA уже 8/33 (2816 бизнесов + 16078 домов = 18894 объектов), Telegram 103 pending/0 posts, service active, 806502400/2147483648 memory, NRestarts=0. 

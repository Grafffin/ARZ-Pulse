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

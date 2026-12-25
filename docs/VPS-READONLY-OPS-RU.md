# Однократное делегирование диагностики VPS

Существующий SSH arzpulse-deploy: NOPASSWD только /usr/local/sbin/arzpulse-deploy без аргументов, действия status и deploy пяти разрешённых файлов. Проверено 25.12 10:38 UTC+04. Не даёт root shell, не разрешает изменение sudoers и произвольный запуск кода. Не использовать деплой для расширения собственных привилегий.

Новый скрипт ops/public_metadata_audit.py: запуск только от непривилегированного пользователя arzpulse; query_only + mode=ro; публичные URL из ограниченного набора провайдеров; только заголовки, даты и URL, последние 7 дней по last_seen; без Telegram-текстов и секретов, без произвольного SQL, аргументов, доступа к ключам, сети, публикации или записи production. 16k строк на DB, 45 с SQLite progress handler. Не выдаёт данные о полноте первичного содержимого. Проверка в памяти: 2/6 допустимых записей, write forbidden; удалённый файл в staging скомпилирован, контрольная сумма совпадает. Live 실행 не выполнен пока владелец не установит разрешение.

Однократное действие от root (не автоматическое изменение прав агентом). Файл уже загружен как /home/arzpulse-deploy/public_metadata_audit.py.pending, контрольная сумма байтов staged (включая конечный перевод строки). Сначала копирование в root-owned временный файл, затем проверка контрольной суммы и только затем установка.

```bash
set -eu
p=/usr/local/libexec/arzpulse-public-metadata.py
r=/etc/sudoers.d/arzpulse-public-metadata
test ! -e "$p" && test ! -e "$r"
t=$(mktemp /root/arzpulse-ops.XXXXXX)
q=$(mktemp /root/arzpulse-sudoers.XXXXXX)
trap 'rm -f "$t" "$q"' EXIT
cp -- /home/arzpulse-deploy/public_metadata_audit.py.pending "$t"
printf '%s  %s\n' e2bba700eadbb631d994f3e740ff26cc67d726c8ce84bf8504fb7a4cdd4d8e01 "$t" | sha256sum -c -
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0644 "$t" "$p"
printf '%s\n' 'arzpulse-deploy ALL=(arzpulse) NOPASSWD: /usr/bin/python3 -I /usr/local/libexec/arzpulse-public-metadata.py' > "$q"
chmod 0440 "$q"
visudo -cf "$q"
install -o root -g root -m 0440 "$q" "$r"
visudo -c
echo ARZPULSE_READONLY_OPS_READY
```

После установки от arzpulse-deploy:
```bash
sudo -n -u arzpulse /usr/bin/python3 -I /usr/local/libexec/arzpulse-public-metadata.py
```

Отключение: root удаляет конкретный /etc/sudoers.d/arzpulse-public-metadata и /usr/local/libexec/arzpulse-public-metadata.py. Не выдавать права на произвольный python/shell, не расширять helper deploy, не передавать исходную DB. Для новых операций используются существующие непривилегированные SSH-команды и безопасные выгрузки; изменение выделенной команды — отдельное решение владельца. Не вводить ключи в открытый чат.

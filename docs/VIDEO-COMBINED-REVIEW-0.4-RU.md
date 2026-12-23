# Локальный видеорадар 0.4 — нейросеть + ключевые фрагменты
24.12.2026 01:44–01:47 UTC+4. Code 685e92acc2df35dd27d8dfa869c302f6d5763c1c, research/video-pilot/combined_review.py. На VPS не развёртывается. Смысловой E5 и ASR/лексические кандидаты из готовой авторизованной задачи объединяются без пересборки речи и без облачных моделей. Если совпали тема и временные интервалы, объединяем их в один фрагмент (не более 45 с до поправки границы), чуть подстраиваем к границам слов, остающиеся разные предложения отдельно. Совпадение двух локальных методов не подтверждает факт. Полный текст, эмбеддинги, margin и local path никогда не передаются в серверный minimal manifest. Человек выбирает точные номера кандидатов, права подтверждает явно. Загружать можно только задачу с точным YouTube/RUTUBE ID, имеющую актуальную ревизию; локальные файлы не отправляются. Не перезаписывает существующий review/clip, хэш исходника проверяется.

## Реальный тест
Разрешённая исходная запись 204,4 с, из прежнего уже распознанного job. 5 исходных лексических + 6 E5 кандидатов объединены в 9, из них 2 пересечённых обоими методами. Выбран candidate №1 для технического теста: 134,59–177,47 с, экспорт 42,90 с (звук 42,88, видео 42,90, оба start_time=0), файл 2 745 299 bytes, SHA adc1d26d358ba93bc77825e1010660b7bfb735a28a09dcea9fdeb6b324c8d0b0. Полный decode audio/video без ошибок. Не пересказывали личный исходник, не загружали его или клип на VPS/Library, не объявляли тему подтверждённым инфоповодом. Эстетический/смысловой выбор должен дополнительно проверить редактор. 
Тесты: новая synthetic merge/dedup/word bounds, source hash/rights, reject tamper/overwrite/unknown ID, selected-only manifest/clip, local-only reject; 6 E5 tests + existing job_review pass. $0.

## Команды (после успешной локальной ASR задачи; Python и локальная E5)
```bash
cd research/video-pilot
python combined_review.py --root /path/to/queue --job JOB_ID build new-review.json --model /path/to/e5
# или --semantic /path/to/previous-semantic.json
python combined_review.py --root /path/to/queue --job JOB_ID preview new-review.json
python combined_review.py --root /path/to/queue --job JOB_ID clip new-review.json 1 selected.mp4 --confirm-rights
# только если запись разрешена и точно привязана к известному видео: 
python combined_review.py --root /path/to/queue --job JOB_ID upload new-review.json 1 4 --url https://YOUR-ARZ-PULSE --revision 2 --confirm-rights
```
Upload просит ограниченный worker token в терминале; передаёт только выбранные minimal timecodes/tags, никакой медиазагрузки. Если раньше уже импортирован другой manifest, сервер не перезапишет редакционное решение. Для настоящего редакционного использования проверять визуальные события и оригиналы, сверять хронологию/смысл.

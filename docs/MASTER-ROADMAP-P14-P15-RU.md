# Master Roadmap · P14–P15

25.12.2026 UTC+04, 01:21–01:24. База d31bbc41ff7436b538938e9ba35fa6801b1bbd50. Только локальные адаптеры и искусственные данные; $0, production/доступ к реальным аккаунтам не изменён.

## P14 — полномочия автора именно на дату решения
- `cases/context/authority.py`: раздельные author_ref (автор ответа), participant_ref (участник/заявитель), affected_ref (затронутый игровой персонаж). Прямой scope case/сервер/мир, exact post_doc_key + current token, typed stable in-game ID binding (не nickname). Автор, который является участником или затронутым, не получает автоматической аттестации. Отдельная capability (complaint/appeal decision или auction result), датированный период [from,to), evidence_ref и current source token. Поздняя должность/поздно опубликованный текущий состав, истекший или отозванный статус, несовпадение ID/сервера/компетенции или перекрытие неоднозначных записей блокируют вывод.
- Положительный результат строго candidate / author_role_applicable=true, authority_verified=false: типизированный источник должен ещё пройти полноценную валидацию происхождения, не устанавливает реальную личность. Никаких внешних запросов/поиска.
- 9 новых тестов; 51/51 context. Реальная source attestation и применение к DTO — P16/P18.

## P15 — отдельные связанные эпизоды
- `events/source_links.py::verify_appeal_link` требует прямой exact public reference на конкретный пост той же игровой меры и субъекта, с допустимым source scope, server/world, current revision и evidence locator обоих эпизодов. Оба исходных поста привязаны к теме; thread-only ссылка остаётся candidate. Раздельные роли decision/appeal/correction, направленная связь appeals/corrects. Прямое позднее уточнение связывается, но не merge: `merge_args=None`, исход эпизода и заявленный результат пересмотра хранятся отдельно, `sanction_cancelled=false`, authority_verified=false. Другой санкции в той же теме либо другому субъекту пересмотр не переносится. Никаких совпадений по нику, досье реального человека или доступа к приватным данным.
- 8 новых tests, включая положительную связь, wrong measure same thread, unknown binding, stale revision, wrong server/direction, тред вместо точного поста, correction, неизвлечённый результат. 51/51 events, 51/51 context, 11/11 brief PASS. Никаких изменений существующей B2 merge logic или production.
 
Следующий P16: связать только текущие доказательства из фактической цепочки ingest → observed card → DTO. Новые P13/P14/P15 adapters нельзя объявить проверенными на живом источнике. Неподтверждённые или недоступные поля остаются unknown; P17–P19 продолжают локальную R1.

"""Private local early-intake view; exact safe links, no raw post body."""
import datetime as dt
import re
from urllib.parse import urlencode
from .tokens import e,badge,empty
ATTENTION={"explicit_reference":"Есть точная ссылка","short_watch":"Короткий сигнал","topic_watch":"Тематический сигнал","question_or_uncertain":"Вопрос или неопределённость"}
LABEL={"moderation":"Жалобы и наказания","outage":"Сбои","auction":"Аукционы","update":"Обновления и события","economy":"Экономика","source_reference":"Ссылка на источник","community":"Игровое сообщество и мероприятия"}
def radar_html(view):
 if not view or view.get("schema")!="observed_radar_intake.v1" or not view.get("available"):
  return empty("Нет доступных источников для ранней проверки","Нужны актуальные публичные каналы и сохранённые наблюдения. Отсутствие источников не означает отсутствие новостей.")+official_notice_html(view.get('official_notices') if view else None)+collector_health_html(view.get('collector_health') if view else None)+topic_comparison_html(view.get('topic_comparison') if view else None)+'<a class="button secondary" href="/?page=radar">Прежний радар</a>'
 out='<section class="card"><div class="row"><h2>Открытые сигналы · 15 минут</h2>'+badge("research_only")+'</div><p class="muted">Это направления для исследования. Сначала точные ссылки, затем короткие сигналы; вопросы отделены. Сервер, факты и независимость сообщений не установлены.</p><div class="row"><div><small>Проверено сообщений</small><h2>'+e(view["examined"])+'</h2></div><div><small>Сигналы</small><h2>'+e(view["lead_count"])+'</h2></div><div><small>Короткие</small><h2>'+e(view["short_leads"])+'</h2></div><div><small>Совпадающие копии</small><h2>'+e(view["copy_count_sample"])+'</h2></div></div><p class="muted">В выборке '+e(view["eligible_sources"])+' разрешённых публичных источников. Это не полный охват игры.</p>'
 if view.get("examined_limit_reached"):out+='<p class="warning">Достигнут предел выборки. Старые сигналы могут не попасть в окно.</p>'
 case_refs=view.get("case_reference_activity") or {}
 if case_refs.get("available"):out+='<p class="muted">Точных текущих версий дел со ссылками в выборке: '+e(case_refs["case_count"])+'. Это указатели, не новые события.</p>'
 notice_refs=view.get("notice_reference_activity") or {}
 if notice_refs.get("available") and notice_refs.get("exact_pointer_messages"):
  out+='<p class="muted">Упоминания анонсов по точной ссылке: '+e(notice_refs["exact_pointer_messages"])+' публикаций, '+e(notice_refs["distinct_current_notices"])+' текущих анонсов. Не независимые подтверждения.</p>'
 out+='</section>'+official_notice_html(view.get('official_notices'))+topic_activity_html(view.get('topic_activity'))+topic_comparison_html(view.get('topic_comparison'))+collector_health_html(view.get('collector_health'))+reference_activity_html(view.get('reference_activity'))+missing_refs_html(view.get('missing_exact_refs'))+'<section class="card"><h2>Свежие ссылки для проверки</h2>'
 if not view["rows"]:out+=empty("Нет отобранных сигналов","При следующей проверке список может измениться.")
 for r in view["rows"]:
  url=r.get("url","")
  if not re.fullmatch(r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}",url):continue
  name=" · ".join(LABEL[x] for x in r["categories"] if x in LABEL) or "Тема неизвестна"
  stamp=dt.datetime.fromtimestamp(r["source_date"],dt.timezone.utc).strftime("%d.%m %H:%M UTC")
  out+='<div class="fact"><div class="row"><strong>'+e(name)+'</strong><small>'+e(stamp)+'</small></div><p class="muted">'+e(ATTENTION.get(r.get("attention"),"Короткий сигнал" if r["short"] else "Тематический сигнал"))+' · Сервер неизвестен · ревизия '+e(r["revision"])+(' · совпадений текста '+e(r["same_text_sample_count"]) if r["same_text_sample_count"]>1 else '')+'</p><a href="'+e(url)+'" rel="noreferrer">Проверить оригинал</a>'
  labels={"same_known_post":"Ссылка на известный пост","same_thread_reference":"Ссылка на известную тему","exact_official_card_reference":"Ссылка на официальную карточку","exact_official_notice_reference":"Точная ссылка на текущий анонс","current_case_missing":"Точный источник, в текущей базе нет дела","unresolved_post":"Точный пост, тема не установлена","official_post_pointer":"Ссылка на официальный пост"}
  for q in r.get("citations",[]):
   target=q.get("target_url","")
   if not re.fullmatch(r"https://(?:forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/)|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|t\.me/arizona_rpcom/[1-9][0-9]{0,9})",target):continue
   label={"lookup_limit":"Предел локальной сверки","current_case_unavailable":"Текущее дело недоступно","post_lookup_unavailable":"Локальная сверка постов недоступна","post_not_in_current_evidence":"Пост не входит в текущие опоры темы","article_url_not_in_current_evidence":"Точная ссылка не совпала с текущей карточкой"}.get(q.get("resolution"),labels.get(q["relationship"],"Ссылка для проверки"))
   out+='<div class="notice"><small>'+e(label)+' · не независимое подтверждение</small><p><a href="'+e(target)+'" rel="noreferrer">Точный первоисточник</a></p>'
   key=q.get("case_key");rev=q.get("case_revision")
   if isinstance(key,str) and re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|notice:[a-f0-9]{32}:[1-9][0-9]{0,9})",key) and type(rev) is int and rev>0:
    href="/editorial-workspace-v1?"+urlencode(dict(id=key,revision=rev,entry="radar"))
    out+='<a class="button secondary" href="'+e(href)+'">Открыть текущее дело</a>'
   out+='</div>'
  out+='</div>'
 out+='</section><section class="card"><h2>Прежние тематические группы</h2><p>Проверено членство: '+e(view["legacy_current_groups"])+' · устаревшие/недоступные: '+e(view["legacy_stale_groups"])+'</p><p class="muted">Группы остаются гипотезами; похожие записи не объединяются в подтверждённое событие.</p>'
 if view.get("legacy_group_scan_truncated"):out+='<p class="muted">Проверена ограниченная часть групп.</p>'
 if view.get("citation_scan_truncated"):out+='<p class="muted">Ссылки проверены в пределах ограниченной выборки.</p>'
 out+='<a class="button secondary" href="/?page=radar">Прежний радар</a></section>'
 return out


def reference_activity_html(data):
 if not data or data.get("schema")!="exact_reference_activity.v1":return ""
 out='<section class="card"><h2>Повторные ссылки на первоисточники</h2><p class="muted">Считаем ссылки на один и тот же известный пост или карточку. Это обсуждение источника, не число независимых свидетелей, не доказательство события.</p>'
 if not data["groups"]:out+=empty("Повторные ссылки пока не найдены","Это не означает, что тема не обсуждается.")
 for group in data["groups"][:8]:
  key=group["case_key"];rev=group["case_revision"]
  if not re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",key) or type(rev) is not int or rev<1:continue
  label="Известный пост" if group["relationship"]=="same_known_post" else "Официальная карточка"
  out+='<div class="fact"><div class="row"><strong>'+e(label)+'</strong><span class="badge unknown">'+e(group["message_count"])+' сообщений · '+e(group["channel_count"])+' каналов</span></div>'
  if group["case_conflict"]:out+='<p class="warning">Сведения в деле расходятся.</p>'
  counts=[x["observed_count"] for x in group["intervals"]]
  out+='<p class="muted">Три равных отрезка окна, от старого к свежему: '+e(" → ".join(map(str,counts)))+'</p>'
  out+='<a href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=key,revision=rev,entry="radar")))+'">Открыть текущее дело</a>'
  target=group["target_url"]
  if re.fullmatch(r"https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+)",target):
   out+='<p><a rel="noreferrer" href="'+e(target)+'">Точный цитируемый первоисточник</a></p>'

  out+='<details class="details"><summary>Цитирующие сообщения (выборка)</summary>'
  for pointer in group["pointers"]:
   link=pointer["url"]
   if re.fullmatch(r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}",link):
    out+='<p><a rel="noreferrer" href="'+e(link)+'">'+e(link)+'</a></p>'
  out+='</details></div>'
 if data["source_sample_limited"] or data["group_limit_reached"] or len(data["groups"])>8:out+='<p class="muted">Показана ограниченная выборка.</p>'
 return out+'</section>'


def missing_refs_html(data):
 if not data or data.get("schema")!="missing_exact_reference_worklist.v1":return ""
 from .radar_missing_refs import TARGET
 labels={"local_case_absent":"Нет текущего дела в локальном снимке","post_thread_unknown":"Тема поста неизвестна","post_not_in_current_evidence":"Пост не входит в текущие опоры темы","article_url_not_in_current_evidence":"Точная ссылка не совпала с текущей карточкой","official_post_body_unchecked":"Текст официального поста не проверен"}
 out='<section class="card"><h2>Недостающие первоисточники</h2><p class="muted">Точные ссылки для дальнейшей проверки, не новые дела. Автоматический внешний запрос отключён. Повторы не доказывают событие.</p><p>Различных указателей: '+e(data["target_count"])+'</p>'
 if not data["rows"]:out+=empty("Нет указателей в этой выборке","Не означает, что все материалы доступны.")
 for row in data["rows"][:8]:
  if not TARGET.fullmatch(row["target_url"]):continue
  out+='<div class="fact"><strong>'+e(labels.get(row["reason"],"Требуется сверка"))+'</strong><p>'+e(row["message_count"])+' сообщений · '+e(row["channel_count"])+' каналов</p><a rel="noreferrer" href="'+e(row["target_url"])+'">Открыть источник вручную</a></div>'
 if data["skipped"]:out+='<p class="muted">Недоступные или не проверенные в пределах лимита ссылки не включены в этот список.</p>'
 if data["source_sample_limited"] or data["display_limited"] or len(data["rows"])>8:out+='<p class="muted">Отображена ограниченная выборка.</p>'
 return out+'</section>'


def topic_activity_html(data):
 if not data or data.get("schema")!="observed_topic_activity.v1" or not data["available"]:return ""
 out='<section class="card"><h2>Пульс тем · три отрезка текущего окна</h2><p class="muted">Широкие темы, не отдельные события. Один пост может попасть в несколько тем. Совпадающие тексты — копии, каналы не равны независимым источникам. Тема «Сбои» отражает сообщения, а не диагностику игры или сборщика.</p>'
 if not data["rows"]:out+=empty("Нет тематических сигналов в выборке","Не означает, что ничего не произошло.")
 for row in data["rows"]:
  out+='<div class="fact"><div class="row"><strong>'+e(LABEL.get(row["topic"],"Неизвестно"))+'</strong><small>'+e(row["channels"])+' каналов</small></div><p>'+e(row["messages"])+' сообщений · '+e(row["distinct_exact_texts"])+' различных текстов · '+e(row["short_messages"])+' коротких</p><p class="muted">От старого к свежему (сообщения): '+e(" → ".join(str(x["messages"]) for x in row["intervals"]))+'</p></div>'
 if data["source_sample_limited"]:out+='<p class="warning">Выборка ограничена. Не сравнивать с полной активностью.</p>'
 return out+'</section>'

HEALTH_LABELS={"fresh_recorded_success":"Недавний сохранённый успешный опрос","stale_success":"Успех давно не обновлялся","partial_poll":"Незавершённый опрос","provider_pause":"Ожидание провайдера","identity_unavailable":"Нет текущего подтверждения канала","collector_error_recorded":"Записана ошибка сборщика","unknown_mapping":"Неоднозначная запись источника","unknown_stamp":"Неизвестны корректные отметки времени","unknown_status":"Нет точного состояния"}
COMPARE_LABELS={"no_current_public_sources":"Нет текущих разрешённых источников","source_selection_limited":"Не полностью сверена выборка источников","collector_freshness_incomplete":"Не у всех источников есть недавний успешный опрос","current_sample_limited":"Ограничено свежее окно","previous_sample_limited":"Ограничено предыдущее окно","current_no_valid_observations":"Нет корректных наблюдений в свежем окне","previous_no_valid_observations":"Нет корректных наблюдений в предыдущем окне","current_observation_gaps":"Пробелы в свежих сообщениях","previous_observation_gaps":"Пробелы в предыдущих сообщениях"}
def collector_health_html(data):
 if not data or data.get("schema")!="local_radar_collector_health.v1":return ""
 out='<section class="card"><h2>Состояние локального сбора</h2><p class="muted">Последние сохранённые отметки опроса разрешённых каналов, не проверка доступности игровых серверов. Даже недавний успех не доказывает непрерывный сбор.</p>'
 if not data["eligible_channels"]:out+=empty("Нет текущих разрешённых каналов","Состояние игры неизвестно.")
 for k,n in data["states"].items():out+='<div class="row"><small>'+e(HEALTH_LABELS.get(k,"Неизвестно"))+'</small><strong>'+e(n)+'</strong></div>'
 if data["selection_limited"] or data["registry_scan_limited"]:out+='<p class="warning">Сверена ограниченная выборка источников.</p>'
 return out+'</section>'
def topic_comparison_html(data):
 if not data or data.get("schema")!="retained_topic_comparison.v1":return ""
 out='<section class="card"><h2>Соседние окна · сохранённые сообщения</h2><p class="muted">Два равных окна времени создания поста; один и тот же текущий список каналов. Это сегодняшний снимок сохранившихся ревизий, не восстановленная история и не доказательство роста новостей.</p>'
 if data["reasons"]:out+='<p class="warning">Разница не вычисляется: '+e("; ".join(COMPARE_LABELS.get(k,"Неизвестно") for k in data["reasons"]))+'.</p>'
 if not data["available"]:return out+'</section>'
 def stamp(t):return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%d.%m %H:%M UTC")
 for label,key in (("Предыдущее","previous"),("Свежее","current")):
  w=data[key];out+='<p><strong>'+e(label)+'</strong> · '+e(stamp(w["start_exclusive"]))+' – '+e(stamp(w["end_inclusive"]))+' · просмотрено '+e(w["inspected"])+' · пригодных текстов '+e(w["valid_texts"])+'</p>'
 for row in data["rows"]:
  prev=row["previous"];cur=row["current"];delta=row["delta_observed_messages"]
  out+='<div class="fact"><strong>'+e(LABEL.get(row["topic"],"Неизвестно"))+'</strong><p>Сообщения: '+e(prev["messages"])+' → '+e(cur["messages"])+' · различные тексты: '+e(prev["distinct_exact_texts"])+' → '+e(cur["distinct_exact_texts"])+' · каналы: '+e(prev["channels"])+' → '+e(cur["channels"])+'</p>'
  if delta is not None:out+='<small>Разница только среди сохранённых наблюдений: '+e(f"{delta:+d}")+'</small>'
  out+='</div>'
 if not data["rows"]:out+='<p class="muted">Тематических указателей в этих выборках нет.</p>'
 return out+'</section>'

NOTICE_FIELDS={"specification":"Комплектация","availability":"Доступность","acquisition":"Способ получения","scope":"Сервер","responsible_authority":"Ответственные","deadline":"Дедлайн","eligibility":"Условия","application_form":"Форма заявки","version_pair":"Указанные версии","property_change":"Заявленное изменение свойства","activation":"Активация","restriction":"Ограничение","item_id":"ID игрового предмета","description_links":"Описания до и после","reward_container_id":"ID игрового кейса или события","reward_version":"Версия списка","reward_list":"Возможные награды","fix_versions":"Заявленные версии исправления","fix_scenario":"Сценарий проверки","fix_problem":"Описанная ошибка"}
from .notice_season import NAMES as SEASON_FIELDS
NOTICE_FIELDS.update(SEASON_FIELDS)
from .notice_speed import NAMES as SPEED_FIELDS
NOTICE_FIELDS.update(SPEED_FIELDS)
from .notice_ranking import NAMES as RANK_FIELDS
NOTICE_FIELDS.update(RANK_FIELDS)
NOTICE_VALUES={"base":"базовая","sport":"спортивная","premium":"премиальная","dealership":"автосалон","auction":"аукцион","game_shop":"игровой магазин","event_reward":"награда за событие","available_stated":"указано, что доступен","announced":"анонсирован","upcoming_stated":"скоро","server_staff_stated":"администрация сервера (указано)"}
def _notice_value(key,value):
 from . import notice_item_change as item
 from . import notice_rewards as reward
 from . import notice_patch_fix as fix
 from . import notice_season as season
 from . import notice_speed as speed
 from . import notice_ranking as rank
 if key in rank.FIELDS:return rank.field_value(key,value)
 if key in speed.FIELDS:return speed.field_value(key,value)
 if key in season.FIELDS:return season.field_value(key,value)
 if key in fix.FIELDS:return fix.field_value(key,value)
 if key in reward.FIELDS:return reward.field_value(key,value)
 if key in item.FIELDS:return item.field_value(key,value)
 if key=="deadline":
  return dt.datetime.fromtimestamp(value["utc"],dt.timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
 if key=="eligibility":
  return "всем игрокам" if value["kind"]=="all_players_stated" else "от "+str(value["level"])+" уровня"
 return NOTICE_VALUES.get(value,value)
def official_notice_html(data):
 if not data or data.get("schema")!="official_notice_preview.v1":return ""
 out='<section class="card"><div class="row"><h2>Официальные анонсы · 24 часа</h2>'+badge("research_only")+'</div><p class="muted">Только текущие сохранённые публикации проверенного публичного канала. Формулировка анонса не подтверждает выдачу, наличие в игре или полномочия автора.</p>'
 if not data.get("available"):
  return out+empty("Проверка источника недоступна","Нет актуального подтверждения источника. Отсутствие результата не означает отсутствие анонсов.")+'</section>'
 out+='<p class="muted">Просмотрено '+e(data["examined"])+' сохранённых записей; точных формулировок '+e(data["matched"])+'. Не полный охват.</p>'
 if data.get("scan_limited") or data.get("display_limited"):out+='<p class="warning">Выборка ограничена. Остальные публикации не проверены или не показаны.</p>'
 for row in data["rows"]:
  url=row["url"]
  if not re.fullmatch(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}",url):continue
  if row["rule_id"]=="F06":
   from .notice_item_descriptions import measurement_value
   old,new=row["item_difference_review"]["observations"]
   out+='<div class="fact"><strong>Расхождение описаний в одной версии · '+e(new["label"])+'</strong><p>Сервер '+e(new["server"])+' · версия '+e(new["version"])+'</p><p>'+e(measurement_value(old["property"]))+' → '+e(measurement_value(new["property"]))+'</p><p class="muted">Два текста одного источника. Факт игрового изменения и наличие анонса не установлены.</p><a href="'+e(old["url"])+'" rel="noreferrer">Описание до</a> · <a href="'+e(new["url"])+'" rel="noreferrer">Описание после</a> · <a class="button secondary" href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=row["case_key"],revision=row["revision"],entry="radar")))+'">Открыть расследование</a></div>'
   continue
  label={"G01":"Новый автомобиль","I01":"Локальная акция","G03":"Изменение свойства предмета","G04":"Возможные награды","F11":"Заявленное исправление","F12":"Сезонный прогресс","G02":"Заявленный рекорд скорости","G05":"Игровой рейтинг"}[row["rule_id"]]
  out+='<div class="fact"><div class="row"><strong>'+e(label)+' · '+e(row["label"])+'</strong><small>Ревизия '+e(row["revision"])+'</small></div><p class="muted">'+e("Указан сервер: "+row["server"] if row["server"] else "Сервер не указан")+'</p>'
  for key,field in row.get("reported_fields",{}).items():
   if key not in NOTICE_FIELDS:continue
   value=field["value"]
   out+='<p><small>'+e(NOTICE_FIELDS[key])+' · строка '+e(field["line"])+' · указано в анонсе</small><br>'
   if key=="application_form" and re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/",value):
    out+='<a href="'+e(value)+'" rel="noreferrer">Указанный адрес формы (не проверен)</a>'
   elif key=="description_links":
    from .notice_item_change import valid_links
    if valid_links(value):out+='<a href="'+e(value["before"])+'" rel="noreferrer">Описание до</a> · <a href="'+e(value["after"])+'" rel="noreferrer">Описание после</a>'
   elif key=="rank_table":
    out+=e(str(len(value))+" строк игрового рейтинга (подробности в карточке)")
   elif key=="reward_list":
    from .notice_rewards import valid_rewards
    if valid_rewards(value):out+='<ul class="mutedlist">'+''.join('<li>'+e(r["label"])+(' · ID '+e(r["item_id"]) if r["item_id"] is not None else '')+'</li>' for r in value)+'</ul>'
   else:out+=e(_notice_value(key,value))
   out+='</p>'
  form=row.get("form_context")
  if form:
   states={"exact_retained_listing":"Точный адрес найден в сохранённой выдаче форума. Назначение темы не подтверждено.","different_server":"Адрес относится к другому серверу. Требуется уточнение.","ambiguous_local_listing":"Локальные данные о теме неоднозначны.","stale_or_invalid_listing":"Наблюдение темы устарело или некорректно.","lookup_limit":"Достигнут предел проверки.","scope_unknown":"Сервер темы не установлен.","not_observed":"Локального наблюдения темы пока нет."}
   out+='<p class="notice">'+e(states.get(form["local_state"],"Проверка формы недоступна"))+'</p>'
  if row["missing"]:
   out+='<p class="muted">Не указано: '+e(", ".join(NOTICE_FIELDS[k] for k in row["missing"]))+'.</p>'
  if row.get("research_tasks"):
   out+='<details class="details"><summary>План проверки · '+e(len(row["research_tasks"]))+'</summary><ul class="mutedlist">'
   for task in row["research_tasks"]:out+='<li>'+e(NOTICE_FIELDS[task["field"]])+': '+e("сведения указаны, нужна независимая опора" if task["reason"]=="statement_needs_independent_proof" else "сведения отсутствуют")+'</li>'
   out+='</ul></details>'
  if row["rule_id"]=="G03":
   from .notice_item_change import practical_question
   out+='<p class="notice"><strong>Сценарий проверки, не результат:</strong> '+e(practical_question(row["reported_fields"]["property_change"]["value"]))+'</p>'
  out+='<p>'+e({"G01":"Уточнить комплектацию, доступность и способ получения.","I01":"Уточнить ответственного, сроки, условия и форму заявки.","G03":"Сопоставить версии описаний, активацию и ограничения; действие в игре пока не доказано.","G04":"Это заявленные возможные награды, не наблюдавшееся выпадение. Получение, полнота списка и вероятность не подтверждены.","F11":"Сверить версию, сценарий и фактический независимый результат; заявление об исправлении не подтверждает внедрение.","F12":"Проверить период, начисление очков, суточный сброс и условия доступности; расчёт не подтверждает достижение уровней.","G02":"Заявленные результаты требуют сравнимых повторных замеров и прежнего рекорда; это не подтверждённое достижение.","G05":"Проверить период и охват; игровая таблица не подтверждает глобальное место или получение награды."}[row["rule_id"]])+'</p><a href="'+e(url)+'" rel="noreferrer">Проверить оригинал</a> <a class="button secondary" href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=row["case_key"],revision=row["revision"],entry="radar")))+'">Открыть расследование</a></div>'
 if not data["rows"]:out+=empty("Точных формулировок не найдено","Неполные, условные и неоднозначные фразы не классифицируются.")
 if data.get("correction_count"):
  out+='<h3>Явные уточнения к прежним анонсам · '+e(data["correction_count"])+' постов / '+e(data["correction_case_count"])+' дел</h3><p class="muted">Указан точный прежний пост и изменены сопоставимые поля. Это заявления источника; итог и действующие условия ещё не подтверждены. Прежняя карточка сохраняет историю и блокирует черновик до сверки связанных уточнений.</p>'
  for row in data["correction_reviews"]:
   old,new=row["old_url"],row["current_url"]
   if not all(re.fullmatch(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}",x) for x in (old,new)):continue
   out+='<div class="fact"><strong>'+e({"I01":"Уточнение срока или условий акции","G01":"Уточнение параметров автомобиля","G03":"Уточнение заявленного свойства предмета","G04":"Уточнение списка возможных наград"}[row["rule_id"]])+'</strong>'
   for v in row["changed_fields"]:
    k=v["field"]
    out+='<p>'+e(NOTICE_FIELDS[k])+': '+e(_notice_value(k,v["previous_value"]))+' → '+e(_notice_value(k,v["current_value"]))+'</p>'
   out+='<a href="'+e(old)+'" rel="noreferrer">Прежний пост</a> · <a href="'+e(new)+'" rel="noreferrer">Уточнение</a> · <a class="button secondary" href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=row["case_key"],revision=row["old_revision"],entry="radar")))+'">Открыть расследование</a></div>'
 if data.get("correction_lookup_limited"):out+='<p class="warning">Достигнут предел проверки уточнений.</p>'
 if data.get("reward_report_count"):
  out+='<h3>Связанные сообщения о наградах · официальный канал · '+e(data["reward_report_count"])+' постов / '+e(data["reward_report_case_count"])+' дел</h3><p class="muted">Указанный результат источника не подтверждает выдачу. Повторные сообщения не являются отдельными получениями; знаменатель и вероятность неизвестны.</p>'
  for row in data["reward_reports"]:
   url=row["url"];target="https://t.me/arizona_rpcom/"+row["case_key"].rsplit(":",1)[1]
   if not all(re.fullmatch(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}",x) for x in (url,target)):continue
   from .notice_rewards import field_value
   out+='<div class="fact"><strong>'+e(row["label"])+'</strong><p>Заявлена награда '+e(field_value("reward_list",[row["reward"]]))+'.</p><a href="'+e(url)+'" rel="noreferrer">Точный отчёт</a> · <a href="'+e(target)+'" rel="noreferrer">Исходный список</a> · <a class="button secondary" href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=row["case_key"],revision=row["target_revision"],entry="radar")))+'">Открыть расследование</a></div>'
 if data.get("reward_report_lookup_limited"):out+='<p class="warning">Достигнут предел проверки сообщений о наградах.</p>'
 if data.get("unresolved_count"):
  out+='<h3>Неоднозначные упоминания · '+e(data["unresolved_count"])+'</h3><p class="muted">Слова совпали, но структура или смысл не установлены. Это только указатели для проверки.</p>'
  for row in data["unresolved"]:
   url=row["url"]
   if re.fullmatch(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}",url):
    label=" · ".join({"vehicle_wording":"Транспорт","server_promotion_wording":"Акция и название сервера","item_property_wording":"Свойство предмета","reward_list_wording":"Возможные награды","fix_wording":"Исправление механики","season_progress_wording":"Сезонный прогресс","speed_record_wording":"Рекорд скорости","ranking_wording":"Игровой рейтинг"}.get(x,"") for x in row["topics"])
    out+='<div class="fact"><strong>'+e(label)+'</strong><p><a href="'+e(url)+'" rel="noreferrer">Проверить формулировку</a></p></div>'
 return out+'</section>'

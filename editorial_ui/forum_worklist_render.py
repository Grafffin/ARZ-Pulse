"""Compact, localized actual evidence-gap queue."""
import re
from urllib.parse import urlencode
from .tokens import e,empty,badge
OPS={"reconcile_current_listing":"Сверить текущую ревизию","read_exact_original":"Проверить точный оригинал","resolve_original_id":"Установить ID первого поста","read_exact_reply":"Проверить точный ответ","resolve_reply_id":"Установить ID ответа","review_current_reply":"Распознать решение в ответе","verify_decision_authority":"Сверить полномочия"}
REASONS={"awaiting_current_revision":"Текущая версия ещё не согласована","original_not_observed":"Исходное сообщение не наблюдалось","original_representation_incomplete":"Неполное представление исходного сообщения","reply_not_observed":"Ответ не наблюдался","reply_representation_incomplete":"Неполное представление ответа","reply_check_pending":"Текущая проверка ответа ещё не завершена","decision_vocabulary_unresolved":"Не распознана формулировка решения","role_or_execution_unverified":"Авторство и исполнение не подтверждены","reply_formal_closure_only":"Только формальное закрытие или процедура. Решение не обнаружено.","reply_context_without_disposition":"В ответе есть конкретные сведения, но нет решения.","reply_status_or_representation_uncertain":"Статус или представления ответа требуют сверки."}
BANDS={"formal_closure_only":"Только закрытие / процедура","no_known_statement":"Нет распознанной формулировки","literal_context_only":"Контекст без решения","explicit_disposition_statement":"Формулировка решения","substantive_administrative_statement":"Содержательное решение / заявление","uncertain_representation":"Требуется сверка ответа","reply_not_observed":"Ответ не наблюдался","legacy_not_reobserved":"Старая запись без наблюдения"}
def html(view):
 if not view:return empty("Очередь форума недоступна","Нет текущего локального снимка.")
 out='<section class="card"><h2>Очередь проверки жалоб</h2><p class="muted">Сохраняется приоритет закрытых тем. Это расчёт по текущим сохранённым сведениям, не запуск повторного запроса.</p><div class="row"><div><small>Проверено тем</small><h2>'+e(view["examined"])+'</h2></div><div><small>Закрытые</small><h2>'+e(view["listing_states"].get("closed",0))+'</h2></div><div><small>Открытые</small><h2>'+e(view["listing_states"].get("open",0))+'</h2></div></div>'
 bands=view.get("reply_content_bands",{})
 if bands:
  out+='<h3>Что содержат изученные ответы закрытых тем</h3><p class="muted">Категории сохранённых формулировок, не доказанные решения. Не считаем формальное закрытие вердиктом.</p><div class="row" style="flex-wrap:wrap">'
  for key,label in BANDS.items():
   if bands.get(key):out+='<span class="badge">'+e(label)+' · '+e(bands[key])+'</span>'
  out+='</div>'
 if view.get("scan_limit_reached"):out+='<p class="muted">Выборка ограничена, это не полный список.</p>'
 if not view["rows"]:out+=empty("Нет текущих задач в выборке","Наличие новых жалоб отдельно не проверялось.")
 for row in view["rows"]:
  out+='<div class="fact"><div class="row"><strong>'+e(OPS.get(row["operation"],"Проверить источник"))+'</strong><small>'+e(row.get("source_scope_label") or "Сервер не уточнён")+' · '+e({"closed":"Закрыта","open":"Открыта","unknown":"Статус неизвестен"}[row["status"]])+'</small></div><p>'+e(REASONS.get(row["reason"],"Не хватает доказательств"))+'</p><p class="muted">Внешняя проверка не запущена.</p>'
  url=row.get("target")
  if isinstance(url,str) and re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?",url):out+='<a href="'+e(url)+'" rel="noreferrer">Точный источник</a> '
  key=row.get("case_key");rev=row.get("case_revision")
  if isinstance(key,str) and re.fullmatch(r"forum:[1-9][0-9]{0,19}",key) and type(rev) is int and rev>0:
   out+='<a href="/editorial-workspace-v1?'+e(urlencode(dict(id=key,revision=rev,entry="radar")))+'">Текущее дело</a>'
  out+='</div>'
 return out+'</section>'

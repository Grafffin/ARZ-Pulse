"""Private case-local source pointers; no factual attribution."""
from datetime import datetime,timezone
from .tokens import e,empty
from cases.brief.observed_public_references import SOURCE
from cases.brief.observed import FORUM,HELP,TG

def html(data):
    if not data or data.get("schema")!="case_public_reference_context.v1":return ""
    out='<section class="card"><h2>Публичные обсуждения · точные ссылки</h2><p class="muted">Указатели из уже сохранённых публичных сообщений за 24 часа. Ссылка ведёт на URL текущего источника, но не доказывает согласие с ним, версию на дату публикации или независимость. Личности не сопоставляются.</p>'
    if data["state"]!="available":
        label={"case_unavailable":"Текущее дело изменилось","no_exact_source_targets":"Точные цели не установлены","source_selection_capped":"Достигнут предел проверки публичных каналов","no_current_public_sources":"Нет текущих разрешённых публичных каналов","local_read_unavailable":"Локальная сверка ссылок недоступна"}.get(data["state"],"Наблюдения недоступны")
        return out+empty(label,"Отсутствие результата не означает отсутствия обсуждений.")+'</section>'
    out+='<div class="row"><small>Просмотрено '+e(data["inspected_rows"])+' · в окне '+e(data["within_window_rows"])+' · каналов в выборке '+e(data["eligible_channels"])+'</small><small>Сообщений с точной ссылкой: '+e(data["exact_source_messages"])+' · только на тему: '+e(data["thread_only_messages"])+' · каналов с указателями: '+e(data["channels_with_pointers"])+'</small></div>'
    if not data["rows"]:out+=empty("Точные указатели пока не найдены","Проверена ограниченная локальная выборка, не весь интернет.")
    def pointer(row):
        if not SOURCE.fullmatch(row["url"]):return ""
        stamp=datetime.fromtimestamp(row["source_date"],timezone.utc).strftime("%d.%m %H:%M UTC")
        part='<div class="fact"><div class="row"><strong>'+("Точная ссылка на опору" if row["relationship"]=="exact_current_source_url" else "Указатель на тему, без точного поста")+'</strong><small>'+e(stamp)+' · рев. '+e(row["revision"])+'</small></div><a rel="noreferrer" href="'+e(row["url"])+'">Открыть обсуждение</a>'
        for u in row["target_urls"][:4]:
            if any(rx.fullmatch(u) for rx in (FORUM,HELP,TG)):part+='<p><a rel="noreferrer" href="'+e(u)+'">Цитируемый первоисточник</a></p>'
        return part+'</div>'
    out+=''.join(pointer(x) for x in data["rows"][:3])
    if len(data["rows"])>3:out+='<details class="details"><summary>Остальные указатели ('+e(len(data["rows"])-3)+')</summary>'+''.join(pointer(x) for x in data["rows"][3:])+'</details>'
    if data["source_selection_limited"] or data["per_peer_cap_reached"] or data["parse_limited"] or data["display_limited"]:
        out+='<p class="warning">Выборка ограничена. Числа не отражают полный охват обсуждения.</p>'
    return out+'</section>'

"""Local editor preview for actual forum gateway archives; no network or DB writes.

Use render_forum_reports from the existing editorial UI after a protected reader
has loaded the allowed archive bytes. No public route or publication action.
"""
import argparse
import datetime
import html
from pathlib import Path
from cases.research.forum_case_packet import packet, report_from_bytes, MAX_REPORTS, MAX_REPORT_BYTES

E=lambda s: html.escape(str(s), quote=True)
TZ=datetime.timezone(datetime.timedelta(hours=4))
UNKNOWN={
    "actual_in_game_execution":"Фактическое исполнение наказания или разбана в игре",
    "reply_authority":"Полномочия автора ответа на момент публикации",
    "independent_sanction_evidence":"Независимые подтверждения причины и решения",
    "complete_context_outside_selected_threads":"Другие связанные темы и полный контекст",
}
CONFLICT={
    "claimed_sanction_dates_differ":"В заявлениях указаны разные даты наказания",
    "claimed_reasons_differ":"В заявлениях указаны разные причины наказания",
}
STYLE="""*{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px/1.55 system-ui}
main{max-width:980px;margin:auto;padding:28px}h1{font-size:clamp(25px,4vw,36px);margin:8px 0}
h2{font-size:19px;margin:0 0 12px}p{margin:8px 0}a{color:#a7c5ff}section,article{border:1px solid #30394c;
border-radius:12px;background:#1a202c;padding:16px;margin:12px 0;overflow-wrap:anywhere}
.meta{color:#a1aec4;font-size:13px}.warning{border-color:#785c36;color:#ffdb9f}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}.stat{background:#232e40;
border:1px solid #34445c;border-radius:10px;padding:14px}.stat b{display:block;font-size:24px}
blockquote{margin:10px 0;padding-left:13px;border-left:3px solid #455e85;white-space:pre-wrap}
small,code{color:#a1aec4}details{margin-top:10px}summary{cursor:pointer}li{margin:6px 0}
@media(max-width:600px){main{padding:14px}section,article{padding:12px}}"""

def _date(ts):
    return datetime.datetime.fromtimestamp(ts,TZ).strftime("%d.%m.%Y %H:%M UTC+4") if ts else "Дата неизвестна"

def _ref(o,label):
    # URL validated by packet builder against exact thread and canonical forum.
    return '<a href="'+E(o["source_url"])+'" target="_blank" rel="noopener noreferrer">'+E(label)+'</a>'

def _coverage(c):
    v=c["reply_coverage"]
    if v["mode"]=="v3_reported":
        return f'Получено ответов: {v["fetched"]} из {v["ids_seen"]}. '+(
            "Все увиденные идентификаторы получены." if v["complete_in_report"] else "Часть увиденных ответов отсутствует.")
    return f'Получено ответов: {v["fetched"]}. Полнота V2 неизвестна.'

def render_forum_reports(raw_reports, thread_ids):
    """Only the builder can create the evidence packet used by the renderer."""
    if not 1<=len(raw_reports)<=MAX_REPORTS:
        raise ValueError("report_bounds")
    p=packet([report_from_bytes(raw) for raw in raw_reports], thread_ids)
    topics=p["case_summaries"]; timeline=p["timeline"]
    visible=sum(o["kind"]=="forum_reply" and bool(o["excerpts"]) for o in timeline)
    heading="Связанные игровые жалобы · "+p["server"] if len(topics)>1 else "Жалоба · "+p["server"]
    s='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>ARZ Pulse · '+E(heading)+'</title><style>'+STYLE+'</style></head><body><main>'
    s+='<p class="meta">ARZ PULSE / РЕДАКЦИОННЫЙ ПРЕДПРОСМОТР</p><h1>'+E(heading)+'</h1><p class="warning">Черновик для проверки. Не подтверждено исполнение наказания; автоматическая публикация отключена.</p>'
    if len(topics)>1:
        s+='<p class="meta">Темы отобраны по явно указанному игровому персонажу и серверу. Не доказано, что речь об одном наказании.</p>'
    s+='<div class="grid">'+''.join('<div class="stat"><b>'+E(v)+'</b>'+E(label)+'</div>' for v,label in [(len(topics),"Темы"),(len(timeline),"Наблюдения"),(visible,"Ответы с текстом"),(len(p["conflicts"]),"Расхождения")])+'</div>'
    s+='<section><h2>Материалы дела</h2>'
    for c in topics:
        tid=c["thread_id"]; observations=[o for o in timeline if o["thread_id"]==tid]
        original=next(o for o in observations if o["kind"]=="complaint_statement")
        s+='<article><h3>Тема '+E(tid)+'</h3><p>'+_ref(original,"Исходная жалоба")+' · '+E(_date(original["published"]))+'</p>'
        s+='<p>Игровой персонаж, указанный в жалобе: <b>'+E(c["game_subject_as_claimed"] or "не установлен")+'</b></p>'
        state={True:"Закрыта",False:"Открыта"}.get(c["closed_as_observed"],"Неизвестно")
        s+='<p>Состояние темы: '+E(state)+' · метка форума: '+E(c["prefix_as_observed"] or "не указана")+'</p>'
        s+='<p>Заявленная причина: '+E(c["claimed_reason"] or "не установлена")+' · заявленная дата: '+E(c["claimed_sanction_date"] or "не указана")+'</p>'
        s+='<p class="meta">'+E(_coverage(c))+' Метка и закрытие темы не подтверждают исполнение решения.</p></article>'
    s+='</section><section><h2>Хронология источников</h2><p class="meta">Даты публикации сообщений, не время игровых событий.</p>'
    for o in timeline:
        label="Заявление в жалобе" if o["kind"]=="complaint_statement" else "Ответ в теме"
        s+='<article><small>'+E(_date(o["published"]))+' · тема '+E(o["thread_id"])+'</small><h3>'+E(label)+'</h3>'
        if o["excerpts"]:
            for line in o["excerpts"]:s+='<blockquote>'+E(line)+'</blockquote>'
        else:s+='<p class="meta">Игровой текст не извлечён. Отсутствие выдержки не означает отсутствие ответа.</p>'
        s+='<p>'+_ref(o,"Открыть источник")+'</p><details><summary>Происхождение</summary><p class="meta">Наблюдение: '+E(_date(o["observed"]))+'<br>SHA-256 входного отчёта: <code>'+E(o["report_sha256"])+'</code></p></details></article>'
    s+='</section><section><h2>Что необходимо проверить</h2>'
    if p["conflicts"]:
        for c in p["conflicts"]:
            s+='<p class="warning">'+E(CONFLICT[c["kind"]])+': '+E(" / ".join(c["values"]))+'</p>'
    else:s+='<p class="meta">Формальных расхождений в извлечённых полях нет. Это не означает отсутствие противоречий.</p>'
    s+='<ul>'+''.join('<li>'+E(UNKNOWN[k])+'</li>' for k in p["unknowns"])+'</ul></section></main></body></html>'
    return s

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report",action="append",required=True,type=Path)
    ap.add_argument("--thread",action="append",required=True)
    args=ap.parse_args()
    if len(args.report)>MAX_REPORTS:raise ValueError("report_bounds")
    raw=[]
    for path in args.report:
        with path.open("rb") as f:raw.append(f.read(MAX_REPORT_BYTES+1))
    print(render_forum_reports(raw,args.thread))

if __name__=="__main__":main()

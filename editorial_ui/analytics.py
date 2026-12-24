"""Private fixture analytics. No real-data placeholder presented as live."""
from editorial_ui.tokens import e,empty
def analytics_html(report):
    if report is None:return empty("Контрольная выборка недоступна","Нет подтверждённых данных; процент неизвестен.")
    if report.get("mode")!="synthetic":return empty("Историческая выборка не аттестована","Показатели пока не выводятся.")
    def ratio(x):return "не определено" if x is None else f"{100*x:.1f}%"
    out='<section class="card"><h2>Контроль качества</h2><p class="warning">Синтетическая выборка; не рабочая лента.</p><p>'+e(report["cohort"])+' · '+e(report["total"])+' событий</p>'
    for k,label in (("detected_ratio","Обнаружение"),("evidence_ratio","Доказательства"),("draft_ratio","Черновик")):
        out+='<div class="fact"><strong>'+e(label)+'</strong><p>'+e(ratio(report[k]))+'</p></div>'
    out+='<p>Критические ошибки в выборке: '+e(report["critical_errors"])+'</p><h3>Причины пропусков</h3>'+''.join('<p>'+e(k)+': '+e(v)+'</p>' for k,v in sorted(report["first_losses"].items()))
    return out+'</section>'

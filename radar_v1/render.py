"""Minimal escaped fixture card. No real sources or publication controls."""
import html
E=lambda v:html.escape(str(v),quote=True)
def radar_preview_html(result):
    if result.get('method')!='radar_v1_synthetic_preview' or result.get('publication_ready') is not False:raise ValueError('fixture preview only')
    body='<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Радар V1</title><style>body{margin:0;background:#10151f;color:#edf1f9;font:15px system-ui}main{max-width:960px;padding:22px;margin:auto}section{background:#192231;border:1px solid #344052;border-radius:12px;padding:16px;margin:12px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:9px}.stat{background:#253044;border-radius:9px;padding:10px}.stat b{display:block;font-size:24px}.muted{color:#a8b4c6}.watch{color:#abecd1}.dim{color:#ffdaa0}h1{font-size:clamp(22px,4vw,32px)}</style><main><h1>Радар · синтетический стенд</h1><p class=muted>Распространение сообщения не является подтверждением факта. Ни один элемент не готов к публикации.</p>'
    for s in result['scenarios']:
        r=s['result'];w=r['aggregates']['1h'];body+='<section><h2>'+E(s['label'])+'</h2><div class=grid>'
        for label,key in [('Сигналы','current_signal_count'),('Известные группы происхождения','known_origin_count'),('Копии','repeated_copy_count'),('Каналы','source_count')]:body+='<div class=stat>'+E(label)+'<b>'+E(w[key])+'</b></div>'
        body+='</div><p class='+('watch' if r['alerts'] else 'dim')+'>'+('Кандидат в редакционную проверку' if r['alerts'] else 'Только наблюдение за распространением')+'</p>'
        for e in r['events']:
            body+='<p class=muted>Событие '+E(e['event_id'])+' · ревизия '+E(e['revision'])+' · уверенность: неизвестна · подтверждение не установлено</p>'
        body+='<p class=muted>Снимков динамики: '+E(len(s['history']))+' · просмотры и реакции не измерены.</p></section>'
    return body+'</main></html>'

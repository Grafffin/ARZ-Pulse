"""Read-only private editor display of actual simple-newsflow draft reports.
The trial report is not a production DB or a permission grant. Every story
is a draft for review, and links are limited to public game source URLs.
"""
import html,re
from urllib.parse import urlsplit
PUBLIC_SOURCE=re.compile(r"https://(?:t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}|forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?)")
def e(x):return html.escape(str(x),quote=True)
def plain(s,cap):
 return s[:cap] if isinstance(s,str) else ""
def paragraphs(s):return "".join("<p>"+e(x)+"</p>" for x in plain(s,4000).split("\n") if x.strip())
def link(u,label):
 if isinstance(u,str) and PUBLIC_SOURCE.fullmatch(u):
  return '<a target="_blank" rel="noopener noreferrer" href="'+e(u)+'">'+e(label)+'</a>'
 return e(label)
def draft_rows(report):
 if not isinstance(report,dict) or report.get('method')!='simple_newsflow_mass_trial_v1' or report.get('publication_ready') is not False or report.get('production_writes')!=0:
  raise ValueError('unsupported trial report')
 result=[]
 for entry in report.get('drafts',[])[:8]:
  if entry.get('state')!='draft_for_manual_qa' or entry.get('publication_ready') is not False:continue
  d=entry.get('draft',{})
  if d.get('publication_ready') is not False:continue
  refs={}
  case=entry.get('case',{})
  for x in case.get('source_packet',{}).get('sources',[])[:6]:
   if isinstance(x.get('lead_id'),str):refs[x['lead_id']]=dict(url=x.get('source_url'),date=x.get('source_date'),label=x.get('title_as_source_label') or x.get('source_type'),scope=x.get('reported_server'))
  for check in case.get('checks',[])[:3]:
   for x in check.get('matches',[])[:8]:
    if x.get('lead_id') in entry.get('extra_source_refs',[]) and x['lead_id'] not in refs:
     refs[x['lead_id']]=dict(url=x.get('source_url'),date=x.get('source_date'),label='Доп. публичный указатель',scope=None)
  claims=[]
  for c in d.get('claims',[])[:12]:
   if not isinstance(c,dict) or c.get('status') not in ('source_claim','typed_mention','unknown'):continue
   keys=c.get('refs',[])
   if not isinstance(keys,list) or not keys or not all(k in refs for k in keys):continue
   claims.append(dict(statement=plain(c.get('statement'),300),status=c['status'],refs=keys))
  if not claims:continue
  result.append(dict(title=plain(d.get('title'),160),lead=plain(d.get('lead'),600),body=plain(d.get('body'),4000),claims=claims,sources=refs,unknowns=[plain(x,200) for x in d.get('unknowns',[])[:20]],interest=entry.get('interest'),checks=case.get('checks',[])[:3],publication_ready=False))
 return result
def render_draft_list(report):
 rows=draft_rows(report);out='<section class="card"><div class="row"><h2>Черновики новостей</h2><span class="badge unknown">Нужна проверка</span></div><p class="muted">Публичные игровые источники. Никакой автоматической публикации. Дополнительные проверки могут не найти новых материалов.</p>'
 out+='<p>Подготовлено: '+e(len(rows))+' · подтверждённый расход: $'+e(f"{report.get('charged_micro',0)/1000000:.6f}")+'</p></section>'
 if not rows:return out+'<section class="card"><h3>Черновики пока не готовы</h3><p class="muted">Проверка не закончилась или модель не вернула допустимый результат.</p></section>'
 status={'source_claim':'Утверждение источника','typed_mention':'Наблюдаемое поле','unknown':'Не установлено'}
 for d in rows:
  out+='<article class="card"><div class="row"><small>Приоритет '+e(d['interest'])+'</small><span class="badge unknown">Редакторский черновик</span></div><h2>'+e(d['title'])+'</h2><p><strong>'+e(d['lead'])+'</strong></p>'+paragraphs(d['body'])
  out+='<h3>Связь с источниками</h3>'
  for c in d['claims']:
   out+='<div class="fact"><small>'+e(status[c['status']])+'</small><p>'+e(c['statement'])+'</p>'
   out+=' · '.join(link(d['sources'][k]['url'],k) for k in c['refs'])+'</div>'
  out+='<h3>Материалы</h3>'
  for k,s in d['sources'].items():out+='<p>'+link(s['url'],s['label'] or k)+' · '+e(s['date'])+'</p>'
  out+='<h3>Что ещё неизвестно</h3><ul>'+''.join('<li>'+e(x)+'</li>' for x in d['unknowns'] if x)+'</ul>'
  out+='<h3>Что проверено локально</h3>'
  for check in d['checks']:
   q=check.get('request',{});out+='<p>'+e(q.get('query'))+' · новых источников: '+e(check.get('new_source_count',0))+' · не подтверждает событие</p>'
  out+='</article>'
 return out

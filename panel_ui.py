import html,datetime,urllib.parse,re,json
E=lambda x:html.escape(str(x),quote=True)
def editorial_model_runtime_card(state):
 state=state or {}
 config=state.get('configuration','disabled')
 phases={'disabled':'Выключен','key_missing_or_invalid':'Ключ не настроен','configured':'Настроен','idle':'Ожидает кандидатов','running':'Анализирует','halted':'Остановлен защитой бюджета','paused_pending':'Ожидается сверка запроса','paused_resources':'Пауза по ресурсам','database_unavailable':'Хранилище недоступно','local_failure':'Локальная ошибка'}
 phase=state.get('phase','disabled') if config=='configured' else config
 budget=state.get('budget') or {}
 total=int(budget.get('lifetime_micro',0));cap=int(budget.get('lifetime_cap_micro',200000))
 today=int(budget.get('today_committed_micro',0))
 saved=sum(int(x) for k,x in (state.get('counts') or {}).items() if k.endswith('_saved'))
 last=state.get('last_cycle',0)
 dt=datetime.datetime.fromtimestamp(last,datetime.timezone.utc).strftime('%d.%m %H:%M UTC') if last else 'ещё не запускался'
 return '<details class="pulse-fold"><summary>ИИ-редактор · '+E(phases.get(phase,'Ожидание'))+'</summary><p class=muted>Автоматический разбор только актуальных обезличенных кандидатов. Модели не подтверждают факты и ничего не публикуют. Лимит $0.05 в сутки, $'+f'{cap/1e6:.2f} всего.</p><p>Учтено с резервами: $'+f'{total/1e6:.5f} · За UTC-сутки: ${today/1e6:.5f} · Новых подсказок в последнем цикле: {saved} · '+E(dt)+'</p><a class=action href="/editorial-model-review">Разобрать результаты ИИ</a> <a class=action href="/editorial-crosslinks">Новые связи Telegram ↔ форум</a> <a class=action href="/editorial-official-tg">Объявления</a> <a class=action href="/editorial-model-state">Диагностика (JSON)</a></details>'
def editorial_crosslink_html(desk):
 p='<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Связи источников</title><style>body{background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.5}main{max-width:960px;margin:auto;padding:24px}a{color:#9dbaff}article{padding:16px;margin:12px 0;background:#1a202c;border:1px solid #30394c;border-radius:12px;overflow-wrap:anywhere}small{color:#a1aec4}</style><main><a href="/?page=editorial">← Редакция</a><h1>Новые связи Telegram ↔ форум</h1><p>Только буквальные ссылки в текущем публичном посте. Не совпадение имён, не независимое доказательство. Нужна ручная проверка.</p>'
 p+='<p>Каналов '+str(desk['channels'])+' · Прочитано локальных сообщений со ссылками '+str(desk['scanned'])+' · Без ревизии '+str(desk['unversioned'])+' · Повторы '+str(desk['duplicates'])+' · Неизвестных тем '+str(desk['unknown_threads'])+'</p>'
 if desk['paused']:p+='<p>Проверка отложена из-за нагрузки.</p>'
 if desk['truncated']:p+='<p>Выборка ограничена; охват неполный.</p>'
 if not desk['items']:p+='<p>Совпадений с текущими карточками пока нет.</p>'
 for x in desk['items']:
  url=x['telegram_url'];eid=x['event_id'];rev=x['event_revision']
  if not re.fullmatch(r'https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}',url) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',eid):continue
  brief='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev));choose='/editorial-tg-choose?'+urllib.parse.urlencode(dict(url=url,q=eid))
  p+='<article><small>'+E(x['publication_date'])+' · '+('Точная ссылка на известный пост' if x['kind']=='same_known_post' else 'Ссылка на ту же тему')+'</small><h3>'+E(x['title_as_source_label'])+'</h3><a href="'+E(url)+'" rel="noopener noreferrer" target="_blank">Оригинал Telegram</a> · <a href="'+E(brief)+'">Фактчек</a> · '+('Уже связано' if x['already_linked'] else '<a href="'+E(choose)+'">Проверить и связать</a>')+'</article>'
 return p+'</main></html>'
def editorial_model_review_html(desk):
 labels={'cheap':'GLM','verify':'Gemini','high':'Высокий','normal':'Обычный','low':'Низкий','review_original':'Читать оригинал','review_authority':'Проверить полномочия источника','review_date':'Проверить дату','check_scope':'Проверить сервер','check_conflict':'Сверить расхождения','find_primary':'Найти первичный источник','review_video':'Просмотреть источник','read_announcement':'Суть объявления','explain_change':'Что изменилось','service_availability':'Доступность игры','participation':'Как участвовать','economy_impact':'Влияние на игровую экономику','verify_conflict':'Сначала устранить противоречие'}
 p='<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Отбор ИИ</title><style>body{background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.5}main{max-width:960px;margin:auto;padding:24px}a{color:#9dbaff}.panel,article{padding:16px;margin:12px 0;background:#1a202c;border:1px solid #30394c;border-radius:12px;overflow-wrap:anywhere}.muted,small{color:#a1aec4}.warn{color:#f1c47b}.good{color:#7ed6aa}.action{margin-right:12px}@media(max-width:600px){main{padding:10px}}</style><main><a href="/?page=editorial">← Редакция</a><h1>ИИ: отбор материалов</h1><p class=muted>Результаты фонового анализа текущих ревизий. Не готовые новости; совпадение ссылок одного происхождения не является независимым подтверждением.</p>'
 p+=editorial_model_runtime_card(desk.get('model'))
 p+='<p>Рассмотрено пакетов: '+str(int(desk.get('scanned_events',0)))+' · Скрыто устаревших/некорректных: '+str(int(desk.get('stale_or_invalid',0)))+'</p>'
 for lane,heading in [('material','Возможные информационные материалы'),('verify','Проверка источников и спорных сюжетов')]:
  p+='<h2>'+heading+'</h2>'
  items=[x for x in desk['items'] if x['lane']==lane]
  if not items:p+='<p class=muted>Нет актуальных результатов в этом разделе.</p>'
  for x in items:
   href=x['href'];safe=href.startswith('/editorial-brief?') or bool(re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',href))
   p+='<article><small>'+E(' + '.join(labels.get(k,k) for k in x['model_stages']))+' · Приоритет проверки: '+E(labels.get(x['priority'],x['priority']))+'</small><h3>'+E(x['title_as_source_label'])+'</h3>'
   p+='<p><b>'+E(labels.get(x['angle'],x['topic']) if x['angle'] else x['topic'])+'</b> · '+E(labels.get(x['action'],x['action']))+'</p>'
   if not x.get('paid_candidate_now',True):p+='<p class=muted>Старая рекомендация: повторный платный анализ теперь исключён, основание слабое.</p>'
   if x['disagreement']:p+='<p class=warn>Модели расходятся по приоритету/теме/углу. Нужна ручная проверка.</p>'
   p+='<p class=muted>Источников выбрано '+str(len(x['selected_sources']))+' · групп происхождения '+str(x['source_groups'])+' · '+('Есть точная ссылка из видео (не подтверждение)' if x['has_video_pointer'] else 'Нет точной связи с видео')+'</p>'
   if safe:p+='<a href="'+E(href)+'" rel="noopener noreferrer">Открыть источник / фактчек</a>'
   p+='</article>'
 return p+'</main></html>'
ADMIN_STYLE = """<style>
:root{color-scheme:dark;--rail:210px;--mint:#56dfc2;--line:#303b50;--quiet:#aab8cf}
body{margin:0;background:#10151f;color:#eaf0fa;font:14px/1.5 system-ui,sans-serif}
body>aside{position:fixed;inset:0 auto 0 0;width:var(--rail);height:100vh;height:100dvh;padding:24px 12px;overflow:auto;background:#141c29;border-right:1px solid var(--line);scrollbar-width:thin}
body>aside h2{display:flex;align-items:center;gap:10px;font-size:17px;font-weight:800;letter-spacing:.055em;margin:0 10px 4px;white-space:nowrap}
body>aside h2:before{content:"";width:30px;height:24px;background:var(--mint);clip-path:polygon(0 46%,20% 46%,33% 4%,52% 77%,65% 24%,77% 46%,100% 46%,100% 57%,72% 57%,68% 49%,52% 100%,34% 30%,27% 57%,0 57%)}
body>aside small{display:block;color:var(--quiet);margin:0 10px 18px;font-size:12px}
body>aside a{display:flex;gap:12px;align-items:center;padding:10px 12px;margin:3px 0;min-height:42px;border-radius:8px;font-weight:550;color:#c2cfe1;text-decoration:none}
body>aside a:before{content:"";width:8px;height:8px;flex:none;border:1px solid currentColor;border-radius:50%;opacity:.6}
body>aside a:hover{color:white;background:#243047}
body>aside a:is(.selected,[aria-current=page]){color:var(--mint);background:#173737;box-shadow:inset 3px 0 var(--mint)}
body>aside a:is(.selected,[aria-current=page]):before{background:currentColor;opacity:1}
:focus-visible{outline:2px solid var(--mint);outline-offset:2px}
body>aside+main{margin-left:var(--rail);padding:clamp(16px,2.4vw,36px);min-width:0;overflow-wrap:anywhere}
main :is(h1,h2,h3){line-height:1.22;letter-spacing:-.02em}
main :is(small,.muted,.meta){color:var(--quiet)}
main :is(.panel,section,article,.metric){background:#182131;border-color:var(--line)}
main summary{cursor:pointer;font-weight:600}
main summary::marker{color:var(--mint)}
main :is(button,input:not([type=checkbox]):not([type=radio]),select,textarea,.action){font:inherit;max-width:100%;min-height:36px}
main :is(button,.action):hover{background:#2b3c54;border-color:#7892ae}
main .toolbar{align-items:center}
main .tablewrap{max-width:100%;overflow-x:auto;scrollbar-color:#506480 #182131}
main th{color:#c3d1e6;background:#1f293b}
main td{vertical-align:top;overflow-wrap:normal}
main tr:hover td{background:#ffffff04}
main .pulse-health{border:1px solid var(--line);padding:10px 14px;border-radius:10px;margin-bottom:18px}
main .metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));gap:7px;margin-bottom:16px}
main .pulse-health .metrics{margin:10px 0 0}
main .metric{min-width:0;padding:10px 12px;border-radius:8px;margin:0}
main .metric b{font-size:16px;font-variant-numeric:tabular-nums;line-height:1.4;margin-top:3px}
@media(max-width:900px){
body>aside{position:static;width:auto;height:auto;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:4px;padding:12px;border:0;border-bottom:1px solid var(--line)}
body>aside h2{grid-column:1/3;margin:0 0 6px}
body>aside small{grid-column:3/-1;text-align:right;margin:0 0 6px;align-self:center;overflow-wrap:anywhere}
body>aside nav{display:contents}
body>aside a{justify-content:center;text-align:center;padding:6px 4px;margin:0;background:#1c2637;font-size:13px;overflow-wrap:anywhere}
body>aside a:before{display:none}
body>aside a:is(.selected,[aria-current=page]){box-shadow:inset 0 -2px var(--mint)}
body>aside+main{margin:0;padding:12px}
main .metric b{font-size:15px}
main :is(.panel,section,article){padding:12px}
main :is(input,textarea,select){font-size:16px}
}
@media(max-width:520px){
body>aside{grid-template-columns:repeat(3,minmax(0,1fr));padding:10px}
body>aside small{font-size:11px}
body>aside a{font-size:12px}
main .toolbar>*{min-width:0;max-width:100%}
}
</style>
<style>
.pulse-fold,.pulse-health{border:1px solid #303d50;border-radius:12px;padding:12px 16px;margin:0 0 12px;background:#151e2c}
.pulse-fold[open]>summary,.pulse-health[open]>summary{margin-bottom:14px}
.pulse-fold>summary,.pulse-health>summary,.event summary{cursor:pointer;font-weight:600;overflow-wrap:anywhere}
.quick{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.quick a{color:#86e9d3;border:1px solid #325751;border-radius:999px;padding:7px 12px;text-decoration:none}
.quick a:hover{background:#21453f}
.event{white-space:normal}.event h2{margin:8px 0;font-size:19px;line-height:1.35}
.event details{padding:7px 0;color:#b9c9de}.event .step{margin:10px 0;border:0;border-left:3px solid #56dfc2;background:#142b30;padding:10px 14px}
.event .action{display:inline-block}.event form{display:flex;gap:8px;flex-wrap:wrap;padding-top:10px}
.event input[name=note]{flex:1;min-width:0}.manage{margin:6px 0;font-size:12px}
.pulse-count{font-variant-numeric:tabular-nums;color:#56dfc2}
@media(max-width:780px){
.sources-list table,.sources-list tbody,.sources-list tr,.sources-list td{display:block;width:auto;min-width:0}
.sources-list tr{padding:10px 0;border-bottom:1px solid #43516c}
.sources-list td{padding:4px 0;border:0;overflow-wrap:anywhere}
.sources-list th:not(:first-child){display:none}
.sources-list th:first-child:after{content:" Выбрать все"}
.sources-list td:nth-child(4):before{content:"Сообщения · "}
.sources-list td:nth-child(5):before{content:"Последний успех · "}
.sources-list td:nth-child(6) form:before{content:"Интервал, сек. "}
.sources-list td:first-child{float:right}
}
</style>"""
BRIEF_STYLE = """<style>
body{background:#10151f;color:#e5edf8}main{max-width:900px}section{border-radius:14px;background:#182231;margin:12px 0;padding:16px}
summary{cursor:pointer;font-weight:650;color:#d4e4f8}details[open]>summary{margin-bottom:12px}
h1{font-size:clamp(22px,4vw,32px);line-height:1.22}h2{font-size:18px}a{color:#6bdfc8}
.jumpbar{gap:12px;justify-content:flex-start;margin:12px 0}progress{accent-color:#56dfc2}
article,section,input,select,textarea,button{min-width:0;max-width:100%;overflow-wrap:anywhere}
@media(max-width:600px){main{padding:12px}section{padding:12px}}
</style>"""
def header(page,n,a,disk,ram,cpu,ok,memory=None,version='—'):
 memory=memory or {}
 def mb(value):return '—' if value is None else f'{value/1024**2:.0f} МБ'
 status={'normal':'Норма','heavy_paused':'Тяжёлые задачи на паузе','critical':'Критическая память','unknown':'Нет замера'}
 nav='<a href="/editorial-desk">Подборка</a><a href="/newsflow">Новости AI</a><a href="/portraits">Портреты</a>'
 for k,v in [('editorial','Редакция'),('radar','Радар'),('forum','Форум'),('feed','Лента'),('video','Видео'),('sources','Источники'),('external','Внешние'),('catalog','Каталог')]:
  active=' class="selected" aria-current="page"' if page==k else ''
  nav+=f'<a{active} href="/?page={k}">{v}</a>'
 health='Сбор активен' if ok else 'Сбор на паузе'
 if memory.get('state') in ('critical','heavy_paused'):health+=' · '+status[memory['state']]
 return f'''<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse</title><style>
 *{{box-sizing:border-box}}body{{margin:0;background:#10131a;color:#e8edf7;font:14px system-ui}}aside{{position:fixed;width:210px;height:100vh;background:#171c27;padding:24px 16px;border-right:1px solid #293142}}aside a{{display:block;padding:12px;margin:6px 0;border-radius:8px;color:#aab8cf;text-decoration:none}}aside a:hover,aside .selected{{background:#293751;color:white}}main{{margin-left:210px;padding:28px;max-width:1600px}}h1,h2{{margin:0 0 16px}}small,.muted{{color:#a1aec4}}a{{color:#9dbaff}}.metrics{{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:24px}}.metric,.panel,section,article{{background:#1a202c;border:1px solid #30394c;border-radius:12px;padding:16px;margin-bottom:12px}}.metric{{flex:1;min-width:120px}}.metric b{{display:block;font-size:21px}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;padding:12px 8px;border-bottom:1px solid #30394c}}th{{color:#a1aec4;font-weight:500}}input,select,textarea,button,.action{{background:#222c40;color:#e8edf7;border:1px solid #43516c;border-radius:7px;padding:8px;text-decoration:none}}button{{cursor:pointer}}.danger{{color:#f3a5a5;border-color:#75474e}}textarea{{width:100%;margin:8px 0}}.toolbar{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}}.good{{color:#7ed6aa}}.warn{{color:#f1c47b}}article{{white-space:pre-wrap;overflow-wrap:anywhere}}summary{{cursor:pointer}}.tablewrap{{overflow-x:auto}}@media(max-width:700px){{aside{{position:static;width:auto;height:auto}}aside a{{display:inline-block}}main{{margin:0;padding:12px}}}}</style>{ADMIN_STYLE}<body><aside><h2>ARZ PULSE</h2><small>Редакционный центр · {E(version)}</small>{nav}</aside><main><details class="pulse-health"><summary><b class="{"good" if ok and memory.get("state")=="normal" else "warn"}">{health}</b> · {n} сообщений · Ресурсы</summary><div class="metrics">'''+''.join(f'<div class="metric"><small>{k}</small><b>{v}</b></div>' for k,v in [('Сообщения',n),('Архив',a),('Свободно',f'{disk:.1f} ГБ'),('RAM процесса',mb(memory.get('rss'))),('RAM сервиса',mb(memory.get('cgroup_used'))+' / '+mb(memory.get('cgroup_limit'))),('Свободная RAM VPS',mb(memory.get('host_available'))),('Ресурсы',status.get(memory.get('state'),'—')),('RAM пик',f'{ram:.0f} МБ'),('CPU load',f'{cpu:.2f}'),('Сбор','Активен' if ok else 'Пауза')])+'</div></details>'
def state(status,joined):
 if status=='Опрос OK':return ('public' if joined==0 else 'ok','Без подписки' if joined==0 else 'Сбор работает','good')
 if status in ('ChannelPrivateError','ChatAdminRequiredError') and joined!=1:return ('join','Требуется доступ','warn')
 if status=='pending':return ('pending','Ожидает проверки','muted')
 return ('error',status,'warn')
def source_table(sources,catalog,joined,managed,timing,hidden,query,titles=None):
 meta={str(i.get('handle','')).lower():i for i in catalog if i.get('platform')=='tg'}
 q=query.get('q',[''])[0]; filt=query.get('filter',['all'])[0]; server=query.get('server',[''])[0]; cat=query.get('category',[''])[0]
 out='<h1>Источники</h1><p class="muted">Публичные каналы проверяются без вступления. Подписка нужна только при ограничении доступа.</p><div class="panel"><form class="toolbar" method=get><input type=hidden name=page value=sources><input name=q placeholder="Название, @username, ссылка" value="'+E(q)+'">'
 for name,selected,options in [('filter',filt,[('all','Все'),('public','Без подписки'),('ok','Работают'),('join','Требуют доступа'),('pending','Ожидают'),('error','Ошибки')]),('server',server,[('','Все серверы')]+[(v,v) for v in sorted({str(i.get('server') or '') for i in meta.values()}-{''})]),('category',cat,[('','Все категории')]+[(v,v) for v in sorted({str(i.get('category') or '') for i in meta.values()}-{''})])]:
  out+=f'<select name="{name}">'+''.join(f'<option value="{E(k)}" {"selected" if k==selected else ""}>{E(v)}</option>' for k,v in options)+'</select>'
 out+='<button>Применить</button><a class="action" href="/?page=sources">Сброс</a></form><form id="bulk" method="post" action="/remove" onsubmit="return confirm(&quot;Удалить выбранные источники? Сообщения сохранятся.&quot;)">'+hidden+'<button class="danger">Удалить выбранные</button></form><div class="tablewrap sources-list"><table><tr><th><input type="checkbox" aria-label="Выбрать все видимые" onchange="document.querySelectorAll(\'input[form=bulk]\').forEach(x=>x.checked=this.checked)"></th><th>Источник</th><th>Доступ</th><th>Сообщения</th><th>Последний успех</th><th>Интервал, сек.</th><th>Действие</th></tr>'
 visible_count=0
 for name,status,peer,count in sources:
  m=meta.get(name.lower(),{});title=m.get('name') or (titles or {}).get(peer) or name; sv=str(m.get('server') or '');ct=str(m.get('category') or '');j=joined.get(name.lower());key,label,style=state(status,j)
  if (filt!='all' and key!=filt and not(filt=='ok' and key=='public')) or (server and sv!=server) or (cat and ct!=cat) or not all(term in f'{title} {(titles or {}).get(peer,"")} {name} @{name} https://t.me/{name} {m.get("url","")} {sv}'.casefold() for term in q.casefold().split()):continue
  visible_count+=1
  success,interval=timing.get(name,(0,300));stamp=datetime.datetime.fromtimestamp(success,datetime.timezone.utc).strftime('%d.%m %H:%M UTC') if success else '—'
  link=f'<a class="action" target="_blank" rel="noopener noreferrer" href="https://t.me/{E(name)}">{"Вступить / запросить доступ" if key=="join" else "Открыть"}</a>' if re.fullmatch('[A-Za-z0-9_]+',name) and not name.isdigit() else '—'
  out+=f'<tr><td><input aria-label="Выбрать {E(name)}" type=checkbox form=bulk name=name value="{E(name)}"></td><td><b>{E(title)}</b><br><small>@{E(name)} · {E(sv)}</small></td><td class="{style}">{E(label)}<br><small>{"Архив · без звука" if peer in managed and j==1 else "Подписан" if j==1 else "Не подписан" if j==0 else "Подписка не проверена"}</small></td><td>{count}</td><td>{stamp}</td><td><form method=post action=/interval>{hidden}<input type=hidden name=name value="{E(name)}"><input style="width:75px" aria-label="Интервал для {E(name)}, сек." type=number name=interval min=120 max=3600 value="{interval}"><button>OK</button></form></td><td>{link}<details class="manage"><summary>Управление</summary><form method=post action=/remove style="display:inline-block;margin-left:6px" onsubmit="return confirm(&quot;Удалить источник? Сообщения сохранятся.&quot;)">{hidden}<input type=hidden name=name value="{E(name)}"><button class="danger">Удалить</button></form></details></td></tr>'
 if not visible_count:out+='<tr><td colspan="7">Нет источников по выбранным фильтрам.</td></tr>'
 return out.replace('<h1>Источники</h1>',f'<h1>Источники</h1><p class="pulse-count">Показано {visible_count} из {len(sources)}</p>',1)+'</table></div></div>'

def external_table(sources,links,hidden,forum_ready=False,forum_calls=0,youtube_ready=False,youtube_calls=0,vk_ready=False,vk_calls=0,*,filters=None,total=None,pageno=1,stats=None,youtube_count=None):
 def stamp(ts):return datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%d.%m %H:%M UTC') if ts else '—'
 def official_link(url):
  u=urllib.parse.urlsplit(url)
  if u.scheme=='https' and u.netloc=='rutube.ru':
   m=re.fullmatch(r'/api/video/person/([0-9]+)/',u.path)
   if m:return 'https://rutube.ru/channel/'+m[1]+'/'
   if re.fullmatch(r'/video/[0-9a-f]{32}/',u.path) and not u.query and not u.fragment:return url
   return ''
  if u.scheme=='https' and u.netloc=='www.youtube.com' and not u.fragment:
   if re.fullmatch(r'/channel/UC[A-Za-z0-9_-]{22}',u.path) and not u.query:return url
   if u.path=='/watch' and re.fullmatch(r'v=[A-Za-z0-9_-]{11}',u.query):return url
   return ''
  if u.scheme=='https' and u.netloc=='vk.com' and not u.query and not u.fragment and re.fullmatch(r'/(?:wall-[1-9][0-9]*_[1-9][0-9]*|[A-Za-z0-9_.-]{2,64})',u.path):return url
  if u.scheme=='https' and u.netloc=='arzhub.top' and not u.query and not u.fragment and re.fullmatch(r'/items/changes(?:/\d{4}-\d{2}-\d{2})?',u.path):return url
  if u.scheme=='https' and u.netloc=='forum.arizona-rp.com' and not u.query and not u.fragment and re.fullmatch(r'/threads/[0-9]+/(?:post-[0-9]+)?',u.path):return url
  if u.scheme=='https' and u.netloc=='arizona-ai.ru':
   m=re.fullmatch(r'/api/v1/forum/category/([0-9]+)/threads/details',u.path)
   if m:return 'https://forum.arizona-rp.com/forums/'+m[1]+'/'
   if u.path=='/api/v1/forum/search/threads':
    node=urllib.parse.parse_qs(u.query).get('nodes',[''])[0]
    return 'https://forum.arizona-rp.com/forums/'+node+'/' if re.fullmatch('[0-9]+',node) else ''
   return ''
  return url if u.scheme=='https' and u.netloc=='chatwoot.arizona-rp.com' and re.fullmatch(r'/hc/arizona-rp/(?:ru/categories/(?:updates|patchnotes)|articles/[0-9]{6,20}-[A-Za-z0-9_-]+)',u.path) and not u.query and not u.fragment else ''
 out='<h1>Внешние источники</h1><p class="muted">Официальные ссылки, форумные метаданные и видео. Бесплатный мониторинг. Полные исходные тексты не копируются и не отправляются в AI.</p>'
 out+=f'<section><a class="action" href="/?page=forum">Открыть форумную редакцию</a><p></p><b>Форум ArizonaAI · все подтверждённые серверы</b><p class=muted>{"Ключ настроен" if forum_ready else "Нужен защищённый серверный ключ (первый цикл запустится автоматически)"} · Запросов за последние 24ч: {forum_calls} (отдельно от AI-квоты). Жалобы и результаты поиска требуют проверки.</p><form method=post action="/forum-enable">{hidden}<button name=enabled value=1 {"disabled" if not forum_ready else ""}>Включить форум</button> <button name=enabled value=0>Пауза форума</button></form></section>'
 out+=f'<section><b>YouTube · {str(youtube_count)+" каналов" if type(youtube_count) is int else "мониторинг"}</b><p class=muted>{"Ключ настроен" if youtube_ready else "Нужен серверный API key (первый цикл запустится автоматически)"} · Резерв запросов за 24ч: {youtube_calls}/2500. Кэш метаданных обновляется либо удаляется за 28 дней. Видео не скачиваются автоматически.</p><form method=post action="/youtube-enable">{hidden}<button name=enabled value=1 {"disabled" if not youtube_ready else ""}>Включить YouTube</button> <button name=enabled value=0>Пауза YouTube</button></form></section>'
 out+=f'<section><b>VK · 39 публичных сообществ (пилот)</b><p class=muted>{"Сервисный ключ настроен" if vk_ready else "Нужен собственный сервисный API-ключ VK; сбор выключен"} · Резерв {vk_calls}/500 запросов за 24ч. Проверка открытости и точной идентичности; без вступления, комментариев и личных профилей.</p><form method=post action="/vk-enable">{hidden}<button name=enabled value=1 {"disabled" if not vk_ready else ""}>Включить VK</button> <button name=enabled value=0>Пауза VK</button></form></section>'
 filters=filters or dict(platform='all',state='all',view='sources',q='')
 stats=stats or {}; labels={'all':'Все','forum':'Форум','youtube':'YouTube','vk':'VK','official':'Новости','arzhub':'ArzHub','rutube':'RUTUBE'}
 def href(**options):return E('/?'+urllib.parse.urlencode(dict(page='external',**{**filters,**options})))
 def select(key,options):
  return f'<select name="{key}">'+''.join(f'<option value="{E(k)}" {"selected" if filters[key]==k else ""}>{E(v)}</option>' for k,v in options)+'</select>'
 if stats:
  out+='<div class="metrics">'+''.join(f'<a class="metric" href="{href(platform=k,p=1)}"><small>{E(labels[k])}</small><b>{v[2]}/{v[0]}</b><small>Успех · включено {v[1]}</small></a>' for k,v in stats.items())+'</div>'
 out+='<section><form class="toolbar" method=get><input type=hidden name=page value=external>'+select('view',[('sources','Источники'),('publications','Публикации')])+select('platform',labels.items())+select('state',[('all','Все состояния'),('enabled','Включены'),('paused','На паузе'),('ok','Работают'),('pending','Ожидают'),('error','Ошибка')])+f'<input name=q value="{E(filters["q"])}" placeholder="Название, ID, ссылка"><button>Найти</button><a class=action href="/?page=external">Сброс</a></form>'
 if total is not None:out+=f'<small>Найдено: {total} · Страница {pageno} из {max(1,(total+39)//40)}</small>'
 if filters['view']=='publications':out+='<p class=muted>Фильтр состояния применяется только к списку источников.</p>'
 out+='</section>'
 form_hidden=hidden+''.join(f'<input type=hidden name="{k}" value="{E(v)}">' for k,v in {**filters,'p':pageno}.items())
 if filters['view']=='sources':
  out+='<div class="panel tablewrap"><table><tr><th>Источник</th><th>Статус</th><th>Записей</th><th>Последняя проверка</th><th>Следующая</th><th>Сбор</th></tr>'
  for sid,label,url,enabled,status,success,due,count in sources:
   link=official_link(url);name=f'<a target="_blank" rel="noopener noreferrer" href="{E(link)}">{E(label)}</a>' if link else E(label)
   out+=f'<tr><td>{name}</td><td class="{"good" if status in ("OK","304 unchanged") else "warn"}">{E(status)}</td><td>{count}</td><td>{stamp(success)}</td><td>{stamp(due) if enabled else "—"}</td><td><form method=post action="/external-toggle">{form_hidden}<input type=hidden name=id value="{E(sid)}"><input type=hidden name=enabled value="{0 if enabled else 1}"><button {"disabled" if ((sid.startswith("forum.") and not forum_ready) or (sid.startswith("youtube.") and not youtube_ready) or (sid.startswith("vk.") and not vk_ready)) and not enabled else ""}>{"Пауза" if enabled else "Включить"}</button></form></td></tr>'
  out+='</table></div>'
  if not sources:out+='<section>Нет источников по фильтру.</section>'
 if filters['view']=='publications' or total is None:
  out+='<h2>Публикации</h2><p class="muted">База первого опроса помечена как архивная; новые ссылки после него отдельно.</p>'
  for row in links:
   title,url,first,last,revision,baseline=row[:6];pub,flags=row[6:8] if len(row)==8 else ('','')
   link=official_link(url);name=f'<a target="_blank" rel="noopener noreferrer" href="{E(link)}">{E(title)}</a>' if link else E(title)
   out+=f'<article><small>{"Первичный снимок" if baseline else "Новая публикация"} · Обнаружено {stamp(first)} · Версия {revision}{' · '+E(pub)+' (время источника)' if pub else ''}{' · '+E(flags) if flags else ''}</small>\n{ name }</article>'
  if not links:out+='<section>Нет публикаций по фильтру.</section>'
 if total is not None:
  for i,label in ((pageno-1,'Назад'),(pageno+1,'Вперёд')):
   if 1<=i<=(total+39)//40:out+=f'<a class=action style="margin-right:8px" href="{href(p=i)}">{label}</a>'
 return out


def video_priority_table(result):
 out='<section class=panel><h2>Видео · приоритет редактора</h2><p class=muted>Последние 7 дней, явно Arizona RP. Приоритет основан только на заголовке, официальном источнике, возрасте и ссылках из описания. Не проверенные факты, не разрешение на использование.</p>'
 out+=f'<small>Кандидатов {result["candidates"]} · групп {result["groups"]} · проверено метаданных {result["scanned"]}{" (ограниченная выборка)" if result["truncated"] else ""}</small>'
 for x in result['items']:
  reason=[]
  if x['official']:reason.append('Официальный канал')
  if x['forum_ref']:reason.append('Ссылка на форум в описании (не проверка факта)')
  if x.get('official_ref'):reason.append('Ссылка на официальный источник в описании')
  reason.extend(x.get('event_topics',[]))
  reason.extend(x['topics'])
  detail='/?'+urllib.parse.urlencode(dict(page='video',q=x['id']))
  original='https://www.youtube.com/watch?v='+x['id']
  count=f' · {x["same_title_count"]} одинаковых заголовков канала' if x['same_title_count']>1 else ''
  out+=f'<article><small>{E(x["channel"])} · {E(x["date"])} · Приоритет {x["score"]}{count}</small><h3><a href="{E(original)}" target="_blank" rel="noopener noreferrer">{E(x["title"])}</a></h3><p class=muted>{E(" · ".join(reason))} · Нужен разрешённый исходник</p><a class=action href="{E(detail)}">Открыть карточку / разметка</a></article>'
 if not result['items']:out+='<p class=muted>Пока нет подходящих непросмотренных роликов. Полный каталог ниже.</p>'
 return out+'</section>'

def video_table(rows,total,page,query,hidden,links=None,suggestions=None,source_choices=None,citation_stats=None):
 links=links or {};suggestions=suggestions or {}
 labels={'new':'Не просмотрено','review':'На проверке','await_media':'Нужен разрешённый исходник','reviewed':'Проверено редактором','discarded':'Неинтересно'}
 colors={'new':'warn','review':'warn','await_media':'muted','reviewed':'good','discarded':'muted'}
 q=query.get('q',[''])[0][:200];state=query.get('state',['all'])[0];source=query.get('source',[''])[0];game=query.get('game',['all'])[0];fresh=query.get('fresh',['all'])[0]
 extra=dict(source=source,game=game,fresh=fresh)
 out='<h1>Видеоразведка</h1><p class="muted">Новые ролики и архив источников. Само видео не скачивается; добавляйте результаты локальной обработки только при наличии права на материал.</p>'
 if citation_stats is not None:
  out+=f'<section class=panel><b>YouTube · ссылки на форум из публичных описаний</b><p>Проверено {citation_stats["checked"]} / {citation_stats["videos"]} видеометаданных · отсутствует описание у {citation_stats["description_absent"]} · ссылки найдены у {citation_stats["with_links"]} роликов</p><small>Проверяется во время штатного опроса. Описание целиком не сохраняется; наличие ссылки не подтверждает содержание видео.</small><p><a class=action href="/editorial-youtube-citations">Очередь ссылок и причины несопоставленности</a></p></section>'
 out+=f'<div class="panel"><form method=get class=toolbar><input type=hidden name=page value=video><input name=q placeholder="Найти ролик" value="{E(q)}"><select name=state>'
 for key,label in [('all','Все статусы')]+list(labels.items()):
  out+=f'<option value="{key}" {"selected" if key==state else ""}>{E(label)}</option>'
 out+='</select>'
 for name,current,options in [('source',source,[('','Все каналы')]+(source_choices or [])),('game',game,[('all','Любая тематика'),('arizona','Явно Arizona RP'),('unknown','Тема требует проверки')]),('fresh',fresh,[('all','Любая дата'),('day','Последние сутки'),('week','Неделя'),('archive','Старые'),('unknown','Дата неизвестна')])]:
  out+=f'<select name="{name}">'+''.join(f'<option value="{E(k)}" {"selected" if k==current else ""}>{E(v)}</option>' for k,v in options)+'</select>'
 out+=f'<button>Найти</button><a class=action href="/?page=video">Сброс</a></form><small>Найдено: {total} · Страница {page}</small></div>'
 for row in rows:
  provider,ident,title,url,revision,baseline,published,flags,st,note,manifest,stale=row[:12]
  source_label=row[12] if len(row)>12 else provider.upper()
  if provider=='rutube' and re.fullmatch('[a-f0-9]{32}',ident):link='https://rutube.ru/video/'+ident+'/'
  elif provider=='youtube' and re.fullmatch('[A-Za-z0-9_-]{11}',ident):link='https://www.youtube.com/watch?v='+ident
  else:link=''
  target=f'<a target="_blank" rel="noopener noreferrer" href="{E(link)}">{E(title)}</a>' if link else E(title)
  inputs=f'{hidden}<input type=hidden name=provider value="{E(provider)}"><input type=hidden name=id value="{E(ident)}"><input type=hidden name=revision value="{revision}">'
  out+=f'<div class=panel><small>{E(source_label)} · {"Первичный снимок" if baseline else "Новая публикация"} · {E(published)} · {E(flags)}</small><h2 style="margin:8px 0">{target}</h2><p class="{colors.get(st,"muted")}">{E(labels.get(st,st))}</p>'
  if stale:out+='<p class=warn>Метаданные изменились. Требуется повторная проверка; прежний результат не считается актуальным.</p>'
  if manifest:
   try:m=json.loads(manifest)
   except (ValueError,TypeError):m=None
   if m:
    out+=f'<div class=panel><b>Импорт локальной разметки</b><p class=muted>{len(m["candidates"])} кандидатов · {m["duration"]:.1f} с · не подтверждённые новости</p>'
    for x in m['candidates']:
     def mmss(secs):return f'{int(secs)//60:02d}:{int(secs)%60:02d}'
     href='/?'+urllib.parse.urlencode(dict(page='video',state=state,q=q,p=page,**extra,suggest_provider=provider,suggest_video=ident,suggest_segment=x['id']))
     out+=f'<div style="padding:8px 0;border-bottom:1px solid #30394c"><b>{mmss(x["start"])}–{mmss(x["end"])}</b> · {E(", ".join(x["topics"]))}{" · низкая уверенность" if x["low_confidence"] else ""} · <a href="{E(href)}">Найти связанные события</a></div>'
     key=(provider,ident,x['id'])
     if key in suggestions:
      out+='<section><small>Тематические подсказки, не доказанная связь. Выберите сами после просмотра.</small>'
      for score,event_id,title,scope,reason in suggestions[key]:
       event_href='/?'+urllib.parse.urlencode(dict(page='editorial',q=event_id))
       out+=f'<div><a href="{E(event_href)}">{E(title)}</a> · {E(event_id)} · <small>{E(scope)} · {E(reason)}</small></div>'
      if not suggestions[key]:out+='<div class=muted>Недостаточно совпадений, не предлагаю случайные события.</div>'
      out+='</section>'
    if m['candidates']:
     out+=f'<details><summary>Связать фрагмент с событием</summary><p class=muted>Скопируйте ID события из вкладки «Редакция». Ссылка — редакторская привязка, не автоматический вердикт.</p><form method=post action="/video-link">{inputs}<select name=segment>'
     for x in m['candidates']:out+=f'<option value="{x["id"]}">{mmss(x["start"])}–{mmss(x["end"])}</option>'
     out+='</select> <input name=event_id placeholder="forum:123456" required><input name=note maxlength=300 placeholder="Что показывает фрагмент?"><label><input type=checkbox name=confirmed value=1 required> Проверил связь</label> <button>Привязать</button></form></details>'
    for x in links.get((provider,ident),[]):
     out+=f'<div><small>{E(x["event_id"])} · {E(x["event_title"])} · {"Связь актуальна" if x["current"] else "Связь устарела, перепроверить"}</small><form method=post action="/video-link">{inputs}<input type=hidden name=event_id value="{E(x["event_id"])}"><input type=hidden name=segment value="{x["segment"]}"><button name=action value=remove>Убрать связь</button></form></div>'
    out+='</div>'
  out+=f'<form method=post action="/video-review">{inputs}<label>Статус <select name=state>'
  for key,label in labels.items():out+=f'<option value="{key}" {"selected" if key==st else ""}>{E(label)}</option>'
  out+=f'</select></label><textarea name=note maxlength=500 rows=2 placeholder="Редакторская заметка">{E(note)}</textarea>'
  if manifest:out+='<label><input type=checkbox name=clear value=1> Удалить разметку</label> '
  out+='<button>Сохранить</button></form>'
  out+=f'<details style="margin-top:12px"><summary>Импортировать результат локального анализа</summary><p class=muted>Вставьте review.json разрешённого исходника, соответствующего именно этому ролику. Загружаются только таймкоды и темы; аудио, видео и полная расшифровка не передаются.</p><form method=post action="/video-import">{inputs}<input type=hidden name=note value="{E(note)}"><textarea name=manifest maxlength=60000 rows=4 required placeholder="review.json"></textarea><label><input type=checkbox name=confirmed value=1 required> Я проверил соответствие исходника и разрешение на обработку.</label> <button>Импортировать разметку</button></form></details></div>'
 if not rows:out+='<section>Нет роликов по этому фильтру.</section>'
 for idx,label in [(page-1,'Назад'),(page+1,'Дальше')]:
  if 1<=idx<=(total+29)//30:
   href='/?'+urllib.parse.urlencode(dict(page='video',state=state,q=q,p=idx,**extra))
   out+=f'<a class=action style="margin-right:8px" href="{E(href)}">{label}</a>'
 return out


def forum_details_table(rows):
 out='<h2>Последние ответы форума</h2><p class=muted>Последний ответ не обязательно является решением администратора. Автоматически распознанные формулировки требуют проверки оригинала.</p>'
 for title,source,phase,status,url,date,label in rows:
  link=f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">Оригинал ответа</a>' if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[0-9]+/post-[0-9]+',url) else ''
  out+=f'<article><small>{E(source)} · {E(status)} · {E(label or ("В очереди" if phase!="manual" else "Ручная проверка"))} · {E(date)}</small>{E(title)} {link}</article>'
 return out

def forum_queue_card(queue):
 states=queue.get('states',{});auction=queue.get('auction_states',{});triage=queue.get('triage',{})
 def metric(k,v,caption):
  return f'<div style="background:#171d29;border:1px solid #30394c;border-radius:9px;padding:12px"><small>{E(k)}</small><b style="display:block;font-size:25px;margin:4px 0">{int(v or 0)}</b><small>{E(caption)}</small></div>'
 out='<section class=panel><h2 style="margin-bottom:6px">Очередь проверки ответов</h2><p class=muted style="margin-top:0">По всем подключённым разделам. Сначала завершаются начатые проверки, затем свежие темы. Это количество задач, не доказанных решений.</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px">'
 out+=metric('Ожидают начала',states.get('thread',0),'Готовы к следующему слоту')
 out+=metric('Начаты',queue.get('in_progress',0),'Список ответов / прямой ответ')
 out+=metric('Найдены ответы',states.get('done_reply',0),'Ссылка на последний ответ')
 out+=metric('Ответов пока нет',states.get('done_no_reply',0),'По доступной странице темы')
 out+='</div>'
 out+=f'<p class=muted>Отложены: <b>{states.get("deferred",0)}</b> · На паузе: <b>{states.get("paused",0)}</b> · Ручная проверка: <b>{states.get("manual",0)}</b> · Устаревшие ревизии: <b>{states.get("stale",0)}</b> · Прочие / неопределённые: <b>{states.get("done_unknown",0)+states.get("other",0)}</b></p>'
 out+=f'<p><b>За час:</b> завершено {queue.get("completed_hour",0)} проверок, найдено {queue.get("replies_hour",0)} ссылок на ответы (актуальные ревизии).</p>'
 recovery=queue.get('original_recovery')
 if recovery:
  counts=(('dispatched','Запросы'),('both','Текст и HTML'),('partial','Одна версия'),('stale','Устарело'),('rate_limited','HTTP 429'),('auth','Ошибки доступа'),('failed','Другие ошибки'))
  out+='<details><summary>Дозагрузка исходных жалоб</summary><p>'+' · '.join(f'{label} <b>{int(recovery.get(key,0))}</b>' for key,label in counts)+'</p><p class=meta>Накопительные счётчики запросов. Текст и HTML относятся к одному сообщению. Совпадение их содержания проверяется отдельно.</p></details>'
 manual=queue.get('manual_complaint_review')
 if manual:
  out+=f'<section style="margin-top:12px;padding:12px;border:1px solid #30394c;border-radius:9px"><h3>Ручная проверка жалоб</h3><p>Ожидают редактора: <b>{int(manual.get("worklist_unrecognized_no_observation",0))}</b> · Есть актуальное ручное наблюдение: {int(manual.get("current_manual_observations",0))} · Закрытые с точным ответом: {int(manual.get("current_closed_with_reply",0))}.</p><a class=action href="/?page=forum&amp;kind=complaint&amp;state=reply_review">Открыть задачи</a><p class=meta>Не автоматически подтверждённые решения. Откройте оригинал и отметьте только то, что лично установили.</p></section>'
 primary=queue.get('primary_context')
 if primary:
  b=primary.get('body_shapes',{});h=primary.get('last_page_crosscheck',{})
  out+=f'<section style="margin-top:12px;padding:12px;border:1px solid #30394c;border-radius:9px"><h3>Контекст первого поста</h3><p>Актуальных наблюдений: <b>{int(primary.get("observed",0))}</b> · Текст и HTML: {int(b.get("both",0))} · Только один формат: {int(b.get("text_only",0))+int(b.get("html_only",0))} · Без тела: {int(b.get("missing_or_invalid",0))}.</p><p class=meta>Указатель последнего поста совпал с обычной страницей: {int(h.get("match",0))}; расхождения: {int(h.get("mismatch",0))}; неизвестно/ожидает: {int(h.get("ambiguous",0))+int(h.get("missing",0))+int(h.get("pending",0))}. Запросов сверх обычного цикла: 0. Пропуск проверки не включён.</p></section>'
 quality=queue.get('reply_quality')
 if quality:
  classifications=quality.get('classification',{});dates=quality.get('reply_date',{});cross=quality.get('status_crosscheck',{});body=quality.get('body_comparison',{})
  out+='<section style="margin-top:12px;padding:12px;border:1px solid #30394c;border-radius:9px"><h3>Качество проверки ответов</h3><p class=meta>Только завершённые актуальные ревизии включённых разделов. Формулировка в тексте не подтверждает полномочия автора или решение; ID в списке не гарантируют порядок публикаций.</p>'
  out+=f'<p><b>Найдена явная формулировка:</b> {int(classifications.get("recognized",0))} · Нераспознано: {int(classifications.get("unrecognized",0))} · Тело отсутствует/короткое: {int(classifications.get("body_unavailable",0))} · Дата неизвестна/некорректна: {int(dates.get("missing_or_invalid",0))}</p>'
  out+=f'<p>Закрытые без распознанной формулировки: <b>{int(quality.get("closed_missing_recognition",0))}</b> · Из них с ответом: {int(quality.get("closed_observed_unrecognized",0))} · Наблюдалась страница с дополнительными ID: {int(quality.get("candidate_pages_for_review",0))} (не доказательство предыдущего решения).</p>'
  out+=f'<p class=meta>Текст/HTML одного ответа: совпадающая формулировка {int(body.get("same_label",0))}, расхождение {int(body.get("conflicting_labels",0))}, возможная цитата/скрытый блок {int(body.get("quoted_or_hidden",0))}, сигнал только в HTML {int(body.get("html_only_signal",0))}. HTML-only не повышает статус; это повод открыть оригинал.</p>'
  out+=f'<p class=meta>Единственный исходный пост на странице 1: {int(classifications.get("no_reply_observed",0))} · Старые метки «нет ответов» без снимка списка: {int(classifications.get("no_reply_legacy",0))} · Неоднозначное / повреждённое основание: {int(classifications.get("unknown",0))+int(classifications.get("invalid_reference",0))}. Статус темы в прямом ответе: совпал {int(cross.get("same",0))}, изменился/некорректен {int(cross.get("changed",0))+int(cross.get("invalid",0))}, отсутствует/не наблюдался {int(cross.get("missing",0))+int(cross.get("unknown",0))}. Дополнительных автоматических запросов: 0.</p></section>'
 timing=queue.get('timing',{})
 if timing.get('slots',0) or timing.get('forum_http_observed',0):
  out+='<details><summary>Пропускная способность · последний час</summary><p class=meta>Слоты и реальные HTTP-вызовы отличаются; HTTP 200 не гарантирует корректную схему или найденный ответ. Показатели появляются после работы обновлённого сборщика.</p>'
  out+=f'<p>Слоты: <b>{int(timing.get("slots",0))}</b> · резервов форума: {int(timing.get("forum_reserved",0))} · наблюдаемых HTTP: {int(timing.get("forum_http_observed",0))} · работа слота p50/p95: {timing.get("work_p50_ms",0)/1000:.1f}/{timing.get("work_p95_ms",0)/1000:.1f} с</p>'
  names={'listing':'Список тем','search_result':'Поиск итога','search_start':'Поиск начала','thread':'Метаданные темы','posts':'Список сообщений','post':'Прямой пост','category':'Категория'}
  for stage,row in sorted(timing.get('forum_stages',{}).items()):
   out+=f'<p class=meta>{E(names.get(stage,stage))}: {int(row.get("count",0))} вызовов · HTTP 200 {int(row.get("http_200",0))} · p95 {row.get("p95_ms",0)/1000:.1f} с</p>'
  out+='</details>'
 else:out+='<p class=meta>Пропускная способность: пока нет замеров нового сборщика.</p>'

 out+=f'<p class=muted>Ещё {queue.get("recent_detail_backfill_eligible",0)} точно датированных недавних тем (до 48 часов от последней активности) без актуальной детализации. Догружаются в свободных штатных слотах после уже ожидающих задач.</p>'
 out+='<details><summary>Свежесть источников и отдельная очередь аукционов</summary><p class=muted>Только дата источника, не время игрового события. Часовые интервалы учитываются лишь при явно указанном часовом поясе.</p>'
 bands=triage.get('source_date_bands',{});exact=triage.get('exact_date_bands',{});total=max(1,triage.get('due_thread_count',0))
 labels={'day':'За сутки','three_days':'1–3 дня','week':'3–7 дней','older':'Старше недели','unknown':'Неизвестна'}
 for key,label in labels.items():
  n=int(bands.get(key,0));pct=round(100*n/total)
  out+=f'<div style="display:grid;grid-template-columns:minmax(85px,135px) 1fr 35px;align-items:center;gap:8px;margin:8px 0"><small>{E(label)}</small><div style="height:7px;border-radius:5px;background:#30394c;overflow:hidden"><div style="background:#7d9de8;height:100%;width:{pct}%"></div></div><b style="text-align:right">{n}</b></div>'
 out+=f'<p class=meta>Точные отметки: ≤2 ч {exact.get("two_hours",0)}, 2–6 ч {exact.get("six_hours",0)}, 6–24 ч {exact.get("day",0)}; без точного времени {exact.get("not_exact",0)}. Ожидают ≥7 часов: {triage.get("waiting_7h_or_more",0)} (обслуживаются по возрасту).</p>'
 out+=f'<div style="padding:12px;border:1px solid #30394c;border-radius:9px"><b>Прямые итоги аукционов</b><p class=muted>В очереди {auction.get("queued",0)} · Отложены {auction.get("deferred",0)} · На паузе {auction.get("paused",0)} · Поля совпали {auction.get("agreement",0)} · Частично {auction.get("partial",0)} · Тело отсутствует {auction.get("body_missing",0)} · Расхождение {auction.get("conflict",0)} · Ручная проверка {auction.get("manual",0)} · Устарели {auction.get("stale",0)}</p><small>Без прямой проверки: {queue.get("auction_without_check",0)} поисковых кандидатов. Доступны для постепенной проверки в штатных слотах: {queue.get("auction_backfill_eligible",0)}. Совпадение полей не подтверждает полномочия автора или победителя.</small></div>'
 out+='</details><div class=toolbar style="margin:12px 0 0"><a class=action href="/?page=forum&amp;state=queued">Темы в очереди</a><a class=action href="/?page=forum&amp;state=answered">С ответами</a><a class=action href="/?page=forum&amp;kind=complaint&amp;state=reply_review">Проверить итог жалобы</a><a class=action href="/?page=forum&amp;kind=result">Итоги аукционов</a><a class=action href="/?page=forum&amp;kind=result&amp;state=unchecked_result">Без прямой проверки</a><a class=action href="/?page=forum&amp;kind=result&amp;state=review_result">Нужен оригинал</a></div></section>'
 return out

def forum_table(rows,total,page,filters,servers,coverage,matrix=None,queue=None,result_links=None,complaint_links=None):
 result_links=result_links or {};complaint_links=complaint_links or {}
 def opt(name,options):
  return f'<select name="{name}">' + ''.join(f'<option value="{E(k)}" {"selected" if filters[name]==k else ""}>{E(v)}</option>' for k,v in options)+'</select>'
 def link(url,label):
  if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[0-9]+/(?:post-[0-9]+)?',url):
   return f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(label)}</a>'
  return E(label)
 def page_url(n):
  return '/?'+urllib.parse.urlencode(dict(page='forum',p=n,**filters))
 out='<h1>Форум</h1><p class=muted>Закрытая жалоба не подтверждает наказание. Сервер указан по разделу форума.</p><details class=pulse-fold><summary>Очередь и покрытие форума</summary>'
 if queue is not None:out+=forum_queue_card(queue)
 out+=f'<section><small>Расписания в выбранных разделах</small><p><b>{coverage[2]} / {coverage[0]}</b> уже опрошено · {coverage[1]} включено</p><small>Первый проход выполняется постепенно; неизвестные серверы не считаются покрытыми.</small></section>'
 if matrix:
  configured=sum(x['configured'] for x in matrix);seen=sum(x['ever_ok'] for x in matrix);fresh=sum(x['fresh_ok'] for x in matrix)
  out+=f'<details class=panel><summary>Покрытие форума по серверам · {seen}/{configured} опрошено</summary><p class=muted>{fresh} расписаний с недавним успешным статусом; это не количество собранных жалоб и не гарантия покрытия всего форума. Числа: хотя бы один успешный опрос / настроено. Свежий статус: включён, OK, ответ не старше двух интервалов.</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:8px">'
  captions={'complaint':'Жалобы','auction':'Аукционы','result':'Итоги','start':'Поиск начала'}
  for group in matrix:
   server=group['server'];href=E('/?'+urllib.parse.urlencode(dict(page='forum',server=server)))
   out+=f'<article style="padding:10px;border:1px solid #30394c;border-radius:10px;margin:0"><a href="{href}"><b>{E(server)}</b></a><p style="margin:5px 0"><b>{group["ever_ok"]}/{group["configured"]}</b> · {group["fresh_ok"]} свежих · {group["enabled"]} включено</p><div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">'
   for k,label in captions.items():
    v=group['kinds'][k];sub=E('/?'+urllib.parse.urlencode(dict(page='forum',server=server,kind=k)))
    out+=f'<small><a href="{sub}">{E(label)}</a> · {v["ever_ok"]}/{v["configured"]}</small>' if v['configured'] else f'<small class=muted>{E(label)} · нет расписания</small>'
   out+='</div></article>'
  out+='</div><p class=muted>Home, Vice City и Mobile 2/3: подтверждённые корни для этого мониторинга пока отсутствуют. Не добавлены автоматически.</p></details>'
 out+='</details>'
 out+='<div class="panel"><form method=get class=toolbar><input type=hidden name=page value=forum>'
 out+=f'<input name=q value="{E(filters["q"])}" placeholder="Название темы, ID, префикс">'
 out+=opt('server',[('','Все серверы')]+[(s,s) for s in servers])
 out+=opt('kind',[('all','Все типы'),('complaint','Жалобы / пересмотры'),('auction','Аукционные темы'),('result','Поиск итогов аукционов'),('start','Поиск начавшихся аукционов')])
 out+=opt('state',[('all','Все статусы'),('open','Открытые'),('closed','Закрытые'),('unknown','Статус неизвестен'),('answered','Есть ссылка на ответ'),('reply_review','Закрытая жалоба: проверить итог'),('queued','Ответ в очереди'),('manual','Ручная проверка'),('agreement','Итог совпал с ответом'),('conflict','Итог: расхождение'),('body_missing','Итог: тело недоступно'),('partial','Итог: частичные поля'),('unchecked_result','Итог: без прямой проверки'),('review_result','Итог: нужна сверка оригинала')])
 out+='<button>Найти</button><a class=action href="/?page=forum">Сброс</a></form>'
 out+=f'<small>Найдено: {total} · Страница {page} из {max(1,(total+29)//30)}</small></div>'
 for provider,ident,title,url,baseline,date,flags,source,phase,status,reply_url,reply_date,reply_label,state,check_state,winner,amount,currency,closed in rows:
  kind_label={'forum_thread':'Тема','forum_result':'Непроверенный итог','forum_candidate':'Кандидат аукциона'}.get(provider,'Форум')
  state_label={'open':'Открыта','closed':'Закрыта','unknown':'Неизвестен'}.get(state,'Неизвестен')
  state_style='good' if state=='open' else 'muted'
  out+=f'<article><small>{E(source)} · {E(kind_label)} · {"Первичный снимок" if baseline else "Новая запись"}</small><div style="font-size:16px;margin:6px 0">{link(url,title)}</div><span class="{state_style}">{E(state_label)}</span> · {E(date)}<br><small>{E(flags)}</small>'
  if phase:
   out+=f'<div style="margin-top:8px"><small>Ответ: {E(reply_label or ("В очереди" if phase in ("thread","posts","post") else "Нет данных"))} · {E(status)} {E(reply_date)}</small>'
   if reply_url:out+=' · '+link(reply_url,'Открыть ответ')
   item=complaint_links.get(ident) if provider=='forum_thread' else None
   if item:
    hint={'current':'Ручное наблюдение есть, не независимое подтверждение','stale':'Наблюдение устарело','none':'Нет ручной проверки итога'}[item['observation']]
    out+=f'<p><a class=action href="{E(item["href"])}">Проверить решение по жалобе</a> <small>{E(hint)}</small></p>'

   out+='</div>'
  if provider=='forum_result':
   labels={'queued':'В очереди проверки','agreement':'Поля совпали с прямым ответом; полномочия автора ещё проверить','partial':'Прямой ответ содержит только часть полей или тема не закрыта','conflict':'Расхождение между поиском и прямым ответом','body_missing':'Тело ответа недоступно или отсутствует явный результат','manual':'Ошибка проверки — открыть оригинал','stale':'Устаревшая проверка'}
   out+=f'<div style="margin-top:8px"><small>Проверка итога: {E(labels.get(check_state,"Ожидает проверки"))}</small>'
   if winner or amount:out+=f'<br><small>В прямом ответе: {E(winner or "не указан")} · {E(amount or "сумма не указана")} {E(currency)}</small>'
   if closed is not None:out+=f' · <small>{"Тема закрыта" if closed else "Тема открыта"}</small>'
   item=result_links.get(ident)
   if item:
    hint={'current':'Ручное наблюдение есть (не независимое подтверждение)','stale':'Наблюдение устарело — перепроверить','none':'Ручного наблюдения нет'}[item['observation']]
    out+=f'<div style="margin-top:8px"><a class=action href="{E(item["href"])}">Открыть редакционную проверку</a> <small>{E(hint)}</small></div>'
   out+='</div>'
  out+='</article>'
 if not rows:out+='<section class=muted>Нет записей по заданному фильтру. Проверьте другой сервер или дождитесь первого опроса.</section>'
 out+='<div class=toolbar>'
 if page>1:out+=f'<a class=action href="{E(page_url(page-1))}">Назад</a>'
 if page*30<total:out+=f'<a class=action href="{E(page_url(page+1))}">Далее</a>'
 return out+'</div>'

def editorial_table(rows,total,page,filters,hidden,video_links=None,servers=(),desk=None):
 video_links=video_links or {}
 filters={'verification':'all','server':'','focus':'all',**filters}
 kinds={'auction':'Аукцион','complaint':'Жалоба / пересмотр','official_update':'Официальное обновление','secondary_change':'Изменения предметов'}
 verifications={'needs_review':'Нужна проверка первоисточника','reply_available':'Получен ответ — проверить решение','same_post_agreement':'Поля двух методов совпали; авторство проверить','conflict':'Расхождение — не публиковать','official_reference':'Официальная ссылка','secondary_reference':'Вторичный источник','unavailable':'Источник недоступен'}
 states={'new':'Новый','review':'На проверке','dismissed':'Отложен'}
 def choose(name,values):
  return f'<select name="{name}">'+''.join(f'<option value="{E(k)}" {"selected" if filters[name]==k else ""}>{E(v)}</option>' for k,v in values)+'</select>'
 def link(url):
  if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[0-9]+/(?:post-[0-9]+)?',url) or re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]+-[A-Za-z0-9_-]+',url) or re.fullmatch(r'https://arzhub\.top/items/changes/\d{4}-\d{2}-\d{2}',url):
   return f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">Оригинал</a>'
  return 'Ссылка не проверена'
 out='<h1>Редакция · карта событий</h1><p class=muted>Кандидаты на новости. Приоритет показывает очерёдность проверки.</p>'
 out+='<nav class="quick"><a href="/?page=editorial&amp;kind=complaint">Жалобы</a><a href="/?page=editorial&amp;kind=auction">Аукционы</a><a href="/?page=editorial&amp;verification=conflict">Расхождения</a><a href="/?page=editorial&amp;focus=concrete">Есть основания</a></nav>'
 if desk is not None:
  out+='<details class=pulse-fold><summary>Рабочий стол редакции · сводка</summary>'
  out+='<div class=panel><h2 style="margin:0 0 6px">Рабочий стол редакции</h2><p class=muted>Глобальные показатели · помогают выбрать материал, не подтверждают факты. Ссылки из видео ведут к той же теме или известному сообщению, но не подтверждают рассказ.</p><p><a class=action href="/editorial-youtube-citations">Разобрать ссылки из YouTube</a></p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px">'
  cards=[('Все события','total','all','all'),('Свежие основания','signals_today','signals','day'),('Конкретные основания · 7 дней','concrete','concrete','all'),('Требуют решения редактора','action','action','all'),('Даты в официальных патчноутах','official_titles','official_titles','all'),('Есть точная ссылка из YouTube','yt_refs','yt_refs','all'),('На первичную проверку','unchecked','unchecked','all'),('Конфликты','conflicts','conflicts','all'),('Связанные истории','related','related','all'),('Пересборка данных','dirty','dirty','all')]
  for label,key,focus,fresh in cards:
   href=E('/?'+urllib.parse.urlencode(dict(page='editorial',focus=focus,fresh=fresh)))
   border='#7ea9fa' if filters['focus']==focus and filters['fresh']==fresh else '#30394c'
   out+=f'<a href="{href}" style="display:block;text-decoration:none;padding:12px;border:1px solid {border};border-radius:8px;background:#1a202c;color:#e8edf7"><small>{E(label)}</small><div style="font-size:25px;font-weight:650">{int(desk.get(key,0))}</div></a>'
  out+=f'<a href="/editorial-official-tg" style="display:block;text-decoration:none;padding:12px;border:1px solid #30394c;border-radius:8px;background:#1a202c;color:#e8edf7"><small>Официальные объявления TG · 3 дня</small><div style="font-size:25px;font-weight:650">{int(desk.get("official_tg",0))}</div></a>'
  out+='</div></div></details>'
 out+='<div class=panel><form method=get class=toolbar><input type=hidden name=page value=editorial>'
 out+=f'<input name=q value="{E(filters["q"])}" placeholder="Тема, сервер, ID события">'+choose('focus',[('all','Все карточки'),('signals','Есть основания для проверки'),('concrete','Конкретные основания · 7 дней'),('action','Решить блокировку проверки'),('official_titles','Даты в официальных заголовках'),('yt_refs','Точные ссылки из YouTube'),('unchecked','Первичная проверка'),('conflicts','Конфликты'),('related','Связанные истории'),('dirty','Пересборка данных')])+choose('kind',[('all','Все типы')]+list(kinds.items()))+choose('state',[('all','Все статусы')]+list(states.items()))+choose('verification',[('all','Любая проверка')]+list(verifications.items()))+choose('server',[('','Все серверы')]+[(v,v) for v in servers])+choose('sort',[('priority','По редакционному приоритету'),('updated','Недавно обнаруженные')])+choose('fresh',[('all','Любая дата'),('day','Последние сутки'),('week','Последняя неделя'),('archive','Старые источники'),('unknown','Дата неизвестна')])+'<button>Поиск</button><a class=action href="/?page=editorial">Сброс</a></form>'
 if filters['focus']=='action':out+='<p class=muted>Конфликт, неподтверждённый сервер или неполное прямое основание в текущих карточках. Исключены отложенные, устаревшие и ожидающие пересборки. Сначала конфликт; не считать очередь готовыми новостями.</p>'
 if filters['focus']=='concrete':out+='<p class=muted>Официальная публикация с датой, свежий явный ответ по закрытой жалобе или согласованный итог аукциона с указанными полями. Это приоритет ручной проверки, не доказанный факт. Сервер — метка источника.</p>'
 out+=f'<small>Событий: {total} · Страница {page} из {max(1,(total+29)//30)}</small></div>'
 for row in rows:
  eid,kind,title,scope,verification,rev,updated,evidence,state,note,source_ts,baseline,score,basis_ts,title_ts,history=row[:16]
  gate=row[16] if len(row)>16 else None
  claims=json.loads(evidence)
  source_time=datetime.datetime.fromtimestamp(source_ts,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC') if source_ts else 'Дата неизвестна'
  basis_time=datetime.datetime.fromtimestamp(basis_ts,datetime.timezone.utc).strftime('%d.%m.%Y UTC') if basis_ts else ''
  out+=f'<article class="event"><small>{E(kinds.get(kind,kind))} · {E(scope or "Общее")}</small><h2>{E(title)}</h2><b class=warn>{E(verifications.get(verification,verification))}</b> · <small>{len(claims)} ссылок-оснований</small><p class=muted style="margin:6px 0"><b>Приоритет {score}/100</b> · Последняя дата источника: {E(source_time)} · {"Первичный снимок" if baseline else "Новая запись после первого опроса"}</p>'
  if filters['focus']=='concrete' and basis_time:out+=f'<small class=good>Дата конкретного основания: {E(basis_time)} · не дата события</small>'
  if title_ts and kind=='official_update':
   out+='<p class=muted>Дата обновления в официальном заголовке: '+E(datetime.datetime.fromtimestamp(title_ts,datetime.timezone.utc).date().isoformat())+' · не дата публикации; отдельно проверить вступление в силу.</p>'
  # Explicit next action, not an automatic verdict.
  if verification=='conflict':next_step='Сверить оригиналы, сервер и тип события; конфликт блокирует публикацию.'
  elif verification=='same_post_agreement':next_step='Проверить полномочия автора, валюту и итог в оригинальном посте. Совпадение двух API не независимо.'
  elif verification=='unavailable':next_step='Источник недоступен. Не публиковать как факт.'
  elif kind=='auction':next_step='Нужны официальный итог, точная ставка, валюта и имя персонажа. Поисковый фрагмент сам по себе не итог.'
  elif kind=='complaint':next_step='Проверить первичное заявление, решение и полномочия ответившего. Закрытая тема не равна наказанию.'
  elif kind=='official_update':next_step='Сверить дату и содержание официального объявления.'
  else:next_step='Сверить изменение с официальным источником или игрой.'
  gate_labels={'ready':('Конкретное основание в окне','Открыть фактчек-бриф, проверить оригинал, затем отметить ручные проверки.'),
   'dismissed':('Отложено редактором','Никакой автоматической публикации.'),
   'conflict':('Противоречие','Сверить оригиналы, раздел и сервер. Не публиковать до устранения расхождения.'),
   'unavailable':('Нет доступа к источнику','Не выдавать отсутствие данных за результат.'),
   'dirty':('Ожидает пересборки','Дождаться штатной сверки текущих ревизий.'),
   'secondary_only':('Только вторичный источник','Найти первичный источник или проверку в игре.'),
   'no_direct_evidence':('Нет прямого основания','Не делать вывод из одного заголовка; проверить первичный пост/ответ.'),
   'stale_or_other':('Устаревшее/неполное основание','Дождаться актуальной сверки источника и ревизии.'),
   'scope_unconfirmed':('Сервер не подтверждён','Сверить раздел темы и конкретный сервер по первичной ссылке.'),
   'official_title_date_only':('Дата только в заголовке','Прочитать объявление и проверить дату публикации отдельно от даты обновления.'),
   'basis_missing_or_invalid':('Основание неполное','Проверить активность источника, точную дату, статус, текст ответа или обязательные поля итога.'),
   'outside_window':('Основание старше 7 дней','Оставить в историческом контексте; искать новое подтверждённое развитие.')}
  if gate in gate_labels:
   why,gate_step=gate_labels[gate]
   out+=f'<details><summary>Причина отбора: {E(why)}</summary>{E(gate_step)}</details>'
  out+=f'<section class=step><small>Следующее действие</small><br>{E(next_step)}</section>'
  brief_href=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)))
  out+=f'<p><a class="action" target="_blank" rel="noopener noreferrer" href="{brief_href}">Открыть фактчек-бриф</a></p>'
  out+=f'<details><summary>Доказательства</summary><small>ID {E(eid)} · Редакция {rev}</small>'
  for claim in claims:
   out+='<div><small>'+E(claim['provider'])+' · v'+E(claim['revision'])+' · '+E(claim.get('check') or claim.get('status') or 'исходная запись')+'</small> '+link(claim['url'])
   if claim.get('reply_url'):out+=' · Ответ: '+link(claim['reply_url'])
   if claim.get('source_scopes'):
    names={'complaint':'раздел жалоб','auction':'торговый раздел','start':'поиск начала','result':'поиск итога'}
    out+=' <br><small>Наблюдалось в разделах (не доказательство сервера): '+E('; '.join(k+' — '+', '.join(names.get(v,v) for v in vs) for k,vs in claim['source_scopes'].items()))+'</small>'
   if claim.get('category_lookup'):
    c=claim['category_lookup'];out+=' <br><small>Прямая категория API: '+E(c.get('server') or 'не определена')+' · ID '+E(c.get('node_id') or '—')+' · '+E(c.get('state'))+'; проверить оригинал</small>'
   if claim.get('reply_label'):out+=' · '+E(claim['reply_label'])
   if claim.get('reply_date'):out+=' · '+E(claim['reply_date'])
   if 'direct_fields' in claim:
    out+=' <small> · В прямом ответе полей результата: '+E(claim['direct_fields'])+'/3 · '+('тема закрыта' if claim.get('direct_closed') is True else 'тема открыта' if claim.get('direct_closed') is False else 'статус неизвестен')+'</small>' 
   out+='</div>'
  out+='</details>'
  for x in video_links.get(eid,[]):
   video_url='https://www.youtube.com/watch?v='+x['id']+'&t='+str(int(x['start']))+'s' if x['provider']=='youtube' and re.fullmatch('[A-Za-z0-9_-]{11}',x['id']) else 'https://rutube.ru/video/'+x['id']+'/' if x['provider']=='rutube' and re.fullmatch('[a-f0-9]{32}',x['id']) else ''
   video_link=f'<a target="_blank" rel="noopener noreferrer" href="{E(video_url)}">{E(x["title"])}</a>' if video_url else E(x['title'])
   out+=f'<div><small>Видео · {x["start"]:.1f}–{x["end"]:.1f} с · {"Привязано редактором" if x["current"] else "Устаревшая связь — перепроверить"}</small> {video_link} · {E(x["note"])}</div>'
  out+='<details><summary>История проверки</summary>'
  for historic_rev,historic_status,observed in history:
   stamp=datetime.datetime.fromtimestamp(observed,datetime.timezone.utc).strftime('%d.%m %H:%M UTC')
   out+=f'<small>v{historic_rev} · {E(stamp)} · {E(verifications.get(historic_status,historic_status))}</small><br>'
  preserve=''.join(f'<input type=hidden name="{E(k if k!="state" else "state_filter")}" value="{E(v)}">' for k,v in {**filters,'p':page}.items())
  out+='</details><details><summary>Статус и заметка · '+E(states.get(state,state))+'</summary><form method=post action="/editorial-review">'+hidden+preserve+f'<input type=hidden name=id value="{E(eid)}"><input type=hidden name=revision value="{rev}"><select name=state>'+''.join(f'<option value="{E(k)}" {"selected" if state==k else ""}>{E(v)}</option>' for k,v in states.items())+f'</select> <input name=note maxlength=500 value="{E(note)}" placeholder="Заметка редактора"><button>Сохранить</button></form></details></article>'
 if not rows:out+='<section class=muted>Нет событий. Сборщик наполняет базу автоматически.</section>'
 out+='<div class=toolbar>'
 if page>1:out+=f'<a class=action href="{E("/?"+urllib.parse.urlencode(dict(page="editorial",p=page-1,**filters)))}">Назад</a>'
 if page*30<total:out+=f'<a class=action href="{E("/?"+urllib.parse.urlencode(dict(page="editorial",p=page+1,**filters)))}">Далее</a>'
 return out+'</div>'

def youtube_discovery_table(rows):
 out='<details class="panel"><summary>Поиск ID дополнительных каналов YouTube</summary><p class=muted>Официальный API. Найденный ID ещё не означает, что аккаунт публикует новости Arizona. Автоматически кандидаты не включаются.</p>'
 for name,status,cid,title,checked in rows:
  label={'pending':'Ожидает','resolved':'ID найден — проверить тематику','already_monitored':'Дубль: уже в мониторинге или пакете','topic_unverified':'Тематика образца не подтверждена','not_found':'Не найден','retry':'Повтор позже'}.get(status,status)
  link=f'<a target="_blank" rel="noopener noreferrer" href="https://www.youtube.com/channel/{E(cid)}">{E(title)}</a>' if re.fullmatch(r'UC[A-Za-z0-9_-]{22}',cid) else '—'
  out+=f'<article>{E(name)} · <small>{E(label)}</small><br>{link}</article>'
 return out+'</details>'

def video_worker_controls(tokens,hidden):
 out='<details class="panel"><summary>Подключение локального видеоработника</summary><p class=muted>Ключ разрешает только импорт минимальной разметки уже известного ролика. Действует 7 дней; не даёт доступ к чтению, настройкам, скачиванию или публикации.</p><form method=post action="/video-worker-token">'+hidden+'<button name=action value=issue>Создать ключ</button></form>'
 for ident,created,expires,revoked,last in tokens:
  exp=datetime.datetime.fromtimestamp(expires,datetime.timezone.utc).strftime('%d.%m %H:%M UTC')
  out+=f'<article><small>Ключ {E(ident)} · {"Отозван" if revoked else "до "+E(exp)}</small>'
  if not revoked:out+=f'<form method=post action="/video-worker-token">{hidden}<input type=hidden name=id value="{E(ident)}"><button name=action value=revoke class=danger>Отозвать</button></form>'
  out+='</article>'
 return out+'</details>'

def manual_auction_observation_html(row):
 labels={'result':'Редактор увидел финальный итог','cancelled':'Редактор увидел отмену','not_final':'Не итоговый пост','unavailable':'Оригинал не удалось прочитать'}
 currencies={'SA$':'SA$','VC$':'VC$','AZ':'AZ','BTC':'BTC','game_dollar_unspecified':'$ (тип игрового доллара не указан)','unknown':'Валюта неизвестна'}
 url=row['post_url'];safe=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}',url)
 link=f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">Исходный пост #{E(row["post_id"])}</a>' if safe else 'Ссылка недоступна'
 out='<b>'+E(labels.get(row['outcome'],'Ручное наблюдение'))+'</b> · '+link
 if row['outcome']=='result':
  amount=row.get('amount') or '—'
  if re.fullmatch(r'[1-9][0-9]{0,17}',amount):amount=f'{int(amount):,}'.replace(',',' ')
  out+='<p>Игровой псевдоним в посте: <b>'+E(row.get('public_game_alias') or '—')+'</b> · Сумма: <b>'+E(amount)+' '+E(currencies.get(row.get('currency'),'—'))+'</b></p>'
 out+='<p class=meta>Дата с оригинала: '+E(row.get('observed_post_date') or 'не указана')+' · '+('Редактор отметил проверку полномочий' if row.get('authority_checked_manually') else 'Полномочия не отмечены')+' · ручное наблюдение, не независимое подтверждение.</p>'
 return out

def manual_complaint_observation_html(row):
 labels={'accepted':'Редактор увидел принятие жалобы','denied':'Редактор увидел отклонение','partial':'Частичное решение','reopened':'Зафиксирован пересмотр / повторное рассмотрение',
  'closed_unspecified':'Закрыта без явного решения в проверенном ответе','not_final':'Проверенный ответ не итоговый','unavailable':'Оригинал не прочитан'}
 url=row.get('post_url','');safe=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}',url)
 link=f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">Исходный ответ #{E(row["post_id"])}</a>' if safe else 'Ссылка недоступна'
 return '<b>'+E(labels.get(row.get('outcome'),'Ручное наблюдение'))+'</b> · '+link+'<p class=meta>Указанная дата оригинала: '+E(row.get('observed_post_date') or 'неизвестна')+' · '+('Редактор отметил проверку полномочий' if row.get('authority_checked_manually') else 'Полномочия не отмечены')+' · ручное наблюдение, не доказанный факт нарушения/наказания.</p>'
def editorial_manual_complaint_html(brief,csrf):
 if brief['kind']!='complaint':return ''
 choices=brief.get('manual_complaint_choices',{});observations=brief.get('manual_complaint_observations',[]);stale=brief.get('manual_complaint_stale',[])
 out='<section id=manual-complaint><h2>Ручная проверка решения по жалобе</h2><p class=meta>Только точный актуальный ответ из собранных оснований. Не исходная жалоба. Фиксируем, что лично увидел редактор, без имени игрока, сырого текста, обвинения или автоматического решения. Запись не меняет машинный статус и не разрешает публикацию.</p>'
 for row in observations:
  out+='<article>'+manual_complaint_observation_html(row)
  if csrf:out+=f'<form method=post action="/editorial-manual-complaint"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=post_id value="{E(row["post_id"])}"><button name=action value=remove>Удалить наблюдение</button></form>'
  out+='</article>'
 for row in stale:
  out+=f'<article class=meta>Наблюдение поста #{E(row["post_id"])} v{row["event_revision"]} устарело, содержание не используется.'
  if csrf:out+=f'<form method=post action="/editorial-manual-complaint"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=post_id value="{E(row["post_id"])}"><button name=action value=remove>Удалить устаревшее</button></form>'
  out+='</article>'
 if not choices:out+='<p class=meta>Нет текущего точного ответа из включённого раздела жалоб. Дождитесь сбора или пересверки.</p>'
 if csrf and choices:
  out+='<details open><summary>Записать наблюдение</summary><p class=meta>Сначала откройте оригинал:</p>'
  for pid,url in choices.items():
   if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}',url):out+=f'<a class=jump href="{E(url)}" target="_blank" rel="noopener noreferrer">Ответ #{E(pid)}</a> '
  out+=f'<form method=post action="/editorial-manual-complaint" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;align-items:end"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}">'
  style='style="display:block;width:100%;margin-top:5px;padding:8px;border:1px solid #465b7b;border-radius:6px;background:#111720;color:#e8edf7"'
  out+='<label>Точный ответ <select name=post_id '+style+'>'+''.join(f'<option value="{E(pid)}">#{E(pid)}</option>' for pid in choices)+'</select></label>'
  out+='<label>Что увидели <select name=outcome '+style+'><option value=not_final>Это не итог</option><option value=accepted>Жалоба принята</option><option value=denied>Жалоба отклонена</option><option value=partial>Частичное решение</option><option value=reopened>Пересмотр / повторное рассмотрение</option><option value=closed_unspecified>Закрыта без ясного решения</option><option value=unavailable>Оригинал недоступен</option></select></label>'
  out+='<label>Дата ответа, если явно указана <input type=date name=source_date '+style+'></label>'
  out+='<label style="grid-column:1/-1"><input type=checkbox name=confirmed value=1 required> Лично проверил оригинал или попытался открыть именно этот ответ</label><label style="grid-column:1/-1"><input type=checkbox name=authority value=1> Проверил полномочия автора (обязательно для принятия, отклонения, частичного решения или пересмотра)</label><button name=action value=save style="grid-column:1/-1">Сохранить наблюдение</button></form></details>'
 return out+'</section>'

def editorial_manual_auction_html(brief,csrf):
 if brief.get('kind')!='auction':return ''
 choices=brief.get('manual_auction_choices',{});observations=brief.get('manual_auction_observations',[]);stale=brief.get('manual_auction_stale',[])
 out='<section id=manual-auction><h2>Проверка итогового поста вручную</h2><p class=meta>Когда API вернул подпись или не разобрал результат, откройте оригинал и внесите только явно указанные игровые поля. Результат не становится автоматически подтверждённым и не меняет статус карточки.</p>'
 def remove(pid):
  return f'<form method=post action="/editorial-manual-auction"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=post_id value="{E(pid)}"><button name=action value=remove>Удалить наблюдение</button></form>' if csrf else ''
 for row in observations:out+='<article>'+manual_auction_observation_html(row)+remove(row['post_id'])+'</article>'
 for row in stale:out+='<article><b>Устаревшее наблюдение</b> · Пост #'+E(row['post_id'])+' · ревизия '+E(row['event_revision'])+'<div class=meta>Поля не экспортируются. Перепроверьте оригинал или удалите.</div>'+remove(row['post_id'])+'</article>'
 if not observations and not stale:out+='<p class=meta>Ручных наблюдений пока нет.</p>'
 if not choices:out+='<p class=meta>Нет актуального прямого поста в основаниях. Сначала дождитесь получения ссылки на ответ.</p>'
 elif csrf:
  out+='<details><summary>Записать наблюдение из оригинала</summary><p class=meta>Доступные оригиналы (в новой вкладке):</p>'
  for pid,url in choices.items():
   if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}',url):out+=f' <a class=jump target="_blank" rel="noopener noreferrer" href="{E(url)}">#{E(pid)}</a> '
  out+=f'<form method=post action="/editorial-manual-auction" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;align-items:end"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}">'
  style='style="display:block;width:100%;margin-top:5px;padding:8px;border:1px solid #465b7b;border-radius:6px;background:#111720;color:#e8edf7"'
  out+='<label>Оригинальный пост <select name=post_id '+style+'>'
  out+=''.join(f'<option value="{E(pid)}">Пост #{E(pid)}</option>' for pid in choices)+'</select></label>'
  out+='<label>Что увидели <select name=outcome '+style+'><option value=result>Финальный итог</option><option value=cancelled>Отмена</option><option value=not_final>Это не итог</option><option value=unavailable>Не удалось прочитать</option></select></label>'
  out+='<label>Публичный игровой псевдоним <input name=game_alias maxlength=36 placeholder="Nickname_Game" '+style+'></label>'
  out+='<label>Сумма — только цифры <input name=amount maxlength=18 inputmode=numeric placeholder="29000000000" '+style+'></label>'
  out+='<label>Валюта <select name=currency '+style+'><option value="">Не заполнять для не-итога</option><option value="SA$">SA$</option><option value="VC$">VC$</option><option value=AZ>AZ</option><option value=BTC>BTC</option><option value=game_dollar_unspecified>$ без указания типа</option><option value=unknown>Неизвестна</option></select></label>'
  out+='<label>Дата с оригинала (если указана) <input name=source_date type=date '+style+'></label>'
  out+='<p class=meta style="grid-column:1/-1">Ник, сумма, валюта — только для финального итога. Для «не удалось прочитать» оставьте поля и дату пустыми.</p>'
  out+='<label style="grid-column:1/-1"><input type=checkbox name=confirmed value=1 required> Лично проверил оригинал или попытался открыть именно этот пост</label><label style="grid-column:1/-1"><input type=checkbox name=authority value=1> Проверил полномочия автора (обязательно для итога или отмены)</label><button name=action value=save style="grid-column:1/-1">Сохранить наблюдение</button></form></details>'
 return out+'</section>'

def editorial_revision_changes_html(history,compact=False):
 states={'needs_review':'Нужна проверка','reply_available':'Есть ответ','same_post_agreement':'Совпадение полей одного поста','conflict':'Расхождение','official_reference':'Официальная ссылка','secondary_reference':'Вторичный источник','unavailable':'Недоступно'}
 labels={'source_revision':'Ревизия источника','thread_status':'Статус темы','reply_post_id':'ID ответа (исторический)','detail_phase':'Этап проверки','reply_status':'Метка ответа','reply_date':'Дата ответа','outcome_check':'Проверка итога','outcome_field_count':'Заполнено полей итога','outcome_closed':'Закрытие торгов','outcome_date':'Дата итогового поста'}
 values={'closed':'Закрыта','open':'Открыта','agreement':'Поля совпали','partial':'Частично','conflict':'Расхождение','body_missing':'Тело недоступно'}
 def fmt(v):
  if v is None:return 'Неизвестно'
  if type(v) is bool:return 'Да' if v else 'Нет'
  if isinstance(v,dict):return str(v.get('day') or 'Неизвестно')+(' '+v['time_utc']+' UTC' if v.get('time_utc') else ' · без точного времени')
  return str(values.get(v,v))
 out='<section><h2>Что изменилось в основаниях</h2><p class=meta>История наблюдений редакции (до 30 дней, максимум 6 переходов), не хронология самого игрового события. Старое состояние не является текущим доказательством.</p>'
 if not history.get('current_snapshot_matches'):return out+'<p class=meta>Текущий исторический снимок отсутствует или не соответствует карточке.</p></section>'
 if not history.get('history_complete'):out+='<p class=meta>История частичная: предыдущие снимки отсутствуют, ограничены или некорректны.</p>'
 if not history.get('transitions'):return out+'<p class=meta>Пока нет сравнимых последовательных ревизий.</p></section>'
 for change in history['transitions'][:2 if compact else 6]:
  stamp=datetime.datetime.fromtimestamp(change['observed_at'],datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
  out+=f'<article><small class=meta>{E(stamp)} · v{change["from_revision"]} → v{change["to_revision"]}</small><div>{E(states.get(change["verification_before"],change["verification_before"]))} → {E(states.get(change["verification_after"],change["verification_after"]))}</div>'
  if change['other_metadata_changed']:out+='<p class=meta>Изменились прочие метаданные карточки; конкретное изменение основания не установлено.</p>'
  for x in change['changes'][:5 if compact else 20]:
   typ={'reference_added':'Добавлен указатель','reference_removed':'Указатель больше не входит в карточку','metadata_changed':'Изменились метки источника'}[x['type']]
   out+=f'<p><b>{E(typ)}</b> · <small>{E(x["provider"])} #{E(x["source_id"])}</small></p>'
   for k,v in x['fields'].items():out+=f'<small class=meta>{E(labels.get(k,k))}: {E(fmt(v["before"]))} → {E(fmt(v["after"]))}</small><br>'
  if change['truncated'] or compact and change['change_count']>5:out+='<p class=meta>Показана часть изменений.</p>'
  out+='</article>'
 return out+'</section>'

def editorial_original_context_html(context):
 if not isinstance(context,dict):return ''
 url=context.get('source_url')
 if not isinstance(url,str) or not re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}',url):return ''
 labels={'both':'Текст и HTML','text_only':'Только текст','html_only':'Только HTML','missing_or_invalid':'Тело недоступно'}
 tags=', '.join(context.get('topics',[])) or 'не определена'
 return f'<section><h2>Исходное заявление / объявление</h2><p><a target="_blank" rel="noopener noreferrer" href="{E(url)}">Открыть первый пост ↗</a></p><p>Тематика: {E(tags)} · {E(labels.get(context.get("body_shape"),"Неизвестно"))} · {E(context.get("source_date") or "Дата неизвестна")}</p><p class=meta>Только контекст исходного поста, не подтверждение обвинения, решения или даты события.</p></section>'

def editorial_brief_html(brief,csrf=None,related_options=None,find=''): 
 # Standalone responsive page; JSON export is an explicit human action.
 types={'auction':'Аукцион','complaint':'Жалоба / пересмотр','official_update':'Официальное обновление','secondary_change':'Изменения предметов'}
 states={'needs_review':'Нужна проверка','reply_available':'Есть ответ, проверить решение','same_post_agreement':'Поля двух методов совпали','conflict':'Расхождение','official_reference':'Официальная ссылка','secondary_reference':'Вторичный источник','unavailable':'Недоступно'}
 source_types={'forum_thread':'Тема форума','forum_result':'Поисковый итог','forum_candidate':'Поисковая тема','official_help':'Официальная публикация','arzhub_changes':'Вторичный источник'}
 def safe_link(value,caption):
  if not isinstance(value,str):return ''
  if re.fullmatch(r'https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|arzhub\.top/items/changes/\d{4}-\d{2}-\d{2})',value):
   return f'<a target="_blank" rel="noopener noreferrer" href="{E(value)}">{E(caption)}</a>'
  return 'Ссылка не подтверждена'
 export=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=brief['event_id'],revision=brief['revision'],format='json')))
 back=E('/?'+urllib.parse.urlencode(dict(page='editorial',q=brief['event_id'])))
 title=E(brief['headline_as_source_label'])
 page='''<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Фактчек</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:950px;padding:24px;margin:auto}nav{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between;margin-bottom:24px}a{color:#a7c5ff}a.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px}h1{font-size:clamp(22px,4vw,36px);line-height:1.25;margin:14px 0;overflow-wrap:anywhere}h2{font-size:18px;margin:0 0 8px}p{margin:8px 0}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0}.meta{color:#a1aec4;font-size:13px}.warning{border-left:4px solid #f1c47b;background:#24242b}.badge{display:inline-block;border:1px solid #715c3f;background:#352d25;color:#ffdca2;border-radius:20px;padding:5px 12px;font-size:13px}progress{width:100%;height:8px;display:block;margin:10px 0 16px;accent-color:#70c3a2}a.jump{color:#a7c5ff;text-decoration:underline;text-underline-offset:3px}.check-state{display:inline-block;font-size:12px;border:1px solid #46536a;border-radius:20px;padding:3px 9px;margin:6px 0 2px;color:#b1bdd4}.check-state.checked{color:#a2e3c9;border-color:#487b67;background:#203d35}.check-state.blocked{color:#ffdaa0;border-color:#83623e;background:#3c3128}button[aria-pressed=true]{border-color:#79b8ff;background:#354d70}li{margin:8px 0}form{display:flex;flex-wrap:wrap;gap:8px;margin:9px 0}button{background:#27344e;border:1px solid #465b7b;border-radius:8px;color:#e8edf7;padding:8px 12px;cursor:pointer}button:focus-visible{outline:2px solid #a7c5ff}#related form{align-items:center}#related label{display:flex;flex-direction:column;gap:4px;max-width:100%;font-size:13px;color:#a1aec4}#related input:not([type=hidden]),#related select{max-width:100%;min-width:0;background:#111720;color:#e8edf7;border:1px solid #465b7b;border-radius:6px;padding:8px}#related input[type=number]{width:100px}#related label:has(input[type=checkbox]){flex-direction:row;align-items:center}article{padding:14px 0;border-bottom:1px solid #30394c;overflow-wrap:anywhere}article:last-child{border:0}footer{color:#a1aec4;font-size:12px;margin:24px 0}@media(max-width:600px){main{padding:14px}section{padding:14px}}</style>'''+BRIEF_STYLE+'''<body><main>'''
 page+=f'<nav><a class=button href="{back}">← К редакции</a><a class=button href="{export}">JSON для локального анализа</a></nav><div class=meta>ARZ PULSE / ФАКТЧЕК · {E(types.get(brief["kind"],brief["kind"]))} · ревизия {brief["revision"]}</div><h1>{title}</h1><p class=meta>Заголовок из источника, не установленный факт · {E(brief["event_id"])}</p><span class=badge>{E(states.get(brief["verification"],brief["verification"]))}</span>'
 page+=f'<nav class="jumpbar"><a href="#checklist">Проверки</a><a href="#evidence">Источники</a><a href="#telegram-pointers">Telegram</a><a href="#related">Связи</a></nav><section class=warning><h2>Публиковать пока нельзя</h2><p>Обязательна ручная проверка оригиналов. Серверы обнаружения: {E(brief["server_labels_not_verified"] or "не определены")}.</p></section>'
 if brief.get('kind')=='complaint':
  from quality.current_lead import current_lead
  from quality.lead_view import render
  lead=current_lead(brief,int(datetime.datetime.now(datetime.timezone.utc).timestamp()))
  if lead:page+=render(lead)
 outline=brief.get('local_editorial_outline')
 if outline:
  page+='<section><h2>Редакционный черновик · '+E(outline['heading'])+'</h2><p class=meta>'+('Есть основа для проверки редактором.' if outline['state']=='draft_for_review' else 'Не хватает сведений для цельного рассказа.')+' Это не готовая новость. Каждый факт — атрибутированное утверждение источника.</p>'
  lookup={f['ref']:f for f in outline['facts']}
  for beat in outline['beats']:
   page+='<article><b>'+E(beat['label'])+'</b>'
   for ref in beat['refs']:
    f=lookup[ref];page+='<p>'+E(f['attributed_text'])+' · '+safe_link(f['source_url'],'Источник')+' <small class=meta>'+E(('Дата доступности: ' if f.get('date_kind')=='explicit_effective_date' else 'Дата сообщения: ')+(f['source_date'] or 'неизвестна'))+'</small></p>'
   page+='</article>'
  reasons={'authority_unverified':'Полномочия автора не проверены','independent_confirmation_missing':'Независимого подтверждения нет','original_specific_context_missing':'Не хватает конкретики из исходного заявления','explicit_disposition_missing':'Явное решение не извлечено','same_post_not_independent':'Два представления одного поста не независимы','explicit_result_incomplete':'Итоговые поля неполные','opening_statement_missing':'Не получен первый пост торгов','opening_terms_missing':'Условия первого поста не извлечены','currency_type_unspecified':'Тип валюты неизвестен','publication_date_unknown':'Дата публикации неизвестна','original_article_not_independently_checked':'Нужна проверка оригинальной статьи'}
  page+='<p class=meta>Что ещё проверить:</p><ul>'+''.join('<li>'+E(reasons.get(x,x))+'</li>' for x in outline['missing'])+'</ul></section>'
 page+=editorial_revision_changes_html(brief.get('revision_changes',{}))
 context=brief.get('official_mechanic_context',[])
 if context:
  page+='<section><details><summary>Справочный контекст игровой механики</summary><p class=meta>Общий явно упомянутый игровой механизм и предшествующая дата изменения. Это не доказательство связи с жалобой или причиной события.</p>'
  for row in context:
   page+='<article><b>'+E(row['mechanic_label'])+'</b> · '+E(row['effective_date'])+'<p>'+safe_link(row['forum_url'],'Упомянутая механика в теме')+' · '+safe_link(row['official_url'],row['official_title'])+'</p>'
   for n in row['claim']['numerics']:page+='<p class=meta>'+('До ' if n['qualifier']=='upper_bound_mentioned' else '')+E(str(n['value']))+' '+E(n['unit'])+' в официальной карточке</p>'
   page+='</article>'
  page+='</details></section>'
 official_help=brief.get('official_help_packet')
 if official_help:
  page+='<section><h2>Изменения из официальной карточки обновления</h2><p>'+safe_link(official_help['url'],'Оригинальная статья')+'</p><p class=meta>Сведения получены из публичного списка официальных статей, не из независимого источника.</p>'
  for key,label in (('title_date','Дата в заголовке'),('effective_date','Явно указанная дата доступности'),('updated_label','Дата изменения карточки')):
   if official_help.get(key):page+='<p class=meta>'+E(label)+': '+E(official_help[key])+'</p>'
  page+='<p class=meta>Дата публикации неизвестна; заголовок и обновление её не заменяют.</p>'
  actions={'added':'Добавлено','fixed':'Исправлено','improved':'Улучшено','increased':'Повышено','decreased':'Снижено','changed':'Изменено'}
  subjects={'sim_auction':'SIM-аукцион','item_market':'Item Market','interserver':'Межсерверные перелёты','anticheat':'Античит','battle_pass':'Боевой пропуск','family':'Семьи','auction':'Аукционы','transport':'Транспорт','inventory':'Предметы','market':'Рынок','performance':'Производительность','mining':'Майнинг','premium':'Премиум','bonus':'Бонусы','quest':'Задания','snow':'Снег','skin':'Скины','bundle':'Наборы','penalty':'Наказания'}
  for claim in official_help['claims'][:30]:
   page+='<article><b>'+E(actions.get(claim['action'],'Изменение'))+'</b> · '+E(', '.join(subjects.get(x,x) for x in claim['subjects']))
   if claim.get('game_bundle'):page+='<p>'+E(claim['game_bundle'])+'</p>'
   for number in claim.get('numerics',[]):page+='<p>'+('До ' if number['qualifier']=='upper_bound_mentioned' else '')+E(str(number['value']))+' '+E(number['unit'])+'</p>'
   page+='</article>'
  page+='</section>'
 auction=brief.get('auction_editorial_packet')
 if auction:
  page+='<section><h2>Итог аукциона · доказательные поля</h2><p class=meta>Поисковый фрагмент и две формы текста одного поста — не независимое подтверждение, полномочия автора неизвестны.</p>'
  reasons={'authority_unverified':'Проверить полномочия автора','same_post_not_independent':'Нужно независимое подтверждение','conflicting_outcomes':'Обнаружено расхождение итогов','explicit_result_incomplete':'Недостаточно явных полей результата','currency_type_unspecified':'Символ $ не определяет тип игровой валюты','opening_statement_missing':'Первичный пост торгов ещё не получен','opening_terms_missing':'Условия торгов не извлечены явно'}
  opening=auction.get('opening')
  if opening:
   labels={'auction_start_bid_mentioned':'Начальная ставка в тексте','auction_step_mentioned':'Шаг ставки в тексте'}
   page+='<article><b>Первичный пост торгов</b> · '+safe_link(opening['source_url'],'Источник')+' · '+E(opening['source_date'])+'<p class=meta>Дата сообщения, а не установленная дата начала аукциона.</p>'
   for term in opening['terms']:page+='<p>'+E(labels.get(term['kind'],'Условие'))+': '+E(term['value'].replace('currency_unspecified_dollar_symbol','тип валюты не уточнён ($)'))+'</p>'
   page+='</article>'
  for r in auction['evidence']:
   page+='<article>'+safe_link(r['source_url'],'Итоговый пост')+' · '+E(r['source_date'])
   if r['complete_fields'] and not auction['conflict']:
    currency=r['currency'] or '$ (тип валюты не указан)'
    page+='<p><b>Игровой псевдоним в тексте:</b> '+E(r['game_alias'])+'<br><b>Сумма в тексте:</b> '+E(r['amount'])+' '+E(currency)+'</p>'
   else:page+='<p class=meta>Поля неполные или расходятся; не выдаём за итог.</p>'
   page+='</article>'
  page+='<ul>'+''.join('<li>'+E(reasons.get(x,x))+'</li>' for x in auction['missing'])+'</ul></section>'
 packet=brief.get('forum_editorial_packet')
 if packet:
  page+='<section><details><summary>Черновой редакционный план</summary><p class=meta>Документ для расследования игрового события, не готовый текст новости. Полномочия автора и итог не подтверждены.</p>'
  sections={'original_claim':'Что сказано в исходном заявлении','observed_replies':'Что сказано в наблюдавшихся ответах','unresolved':'Что требуется подтвердить'}
  reasons={'authority_unverified':'Полномочия автора ответа','independent_confirmation_missing':'Независимое подтверждение','original_specific_context_missing':'Конкретика исходного заявления','inconsistent_reply_statements':'Противоречащие ответы','explicit_disposition_missing':'Явная формулировка решения'}
  labels={'outcome_phrase_mentioned':'Утверждение об исходе','administrative_statement_mentioned':'Утверждение о действии или статусе','penalty_duration_mentioned':'Упомянутый срок','rule_reference_mentioned':'Упомянутый пункт правил','game_amount_mentioned':'Упомянутая игровая сумма'}
  lookup={f['ref']:f for f in packet['claims']}
  for section in packet['plan']:
   page+='<article><b>'+E(sections[section['section']])+'</b>'
   for ref in section['refs']:
    f=lookup[ref];page+='<p>'+E(labels.get(f['kind'],'Сведение'))+' · '+safe_link(f['source_url'],'Источник')+' · '+E(ref[:8])+'</p>'
   for reason in section.get('missing',[]):page+='<p class=meta>'+E(reasons.get(reason,reason))+'</p>'
   page+='</article>'
  page+='</details></section>'
 case=brief.get('forum_case_timeline')
 if case:
  if case['outcome_conflict']:
   page+='<p class=badge>Сведения расходятся. Итог требует проверки.</p>'
   labels={'opposing_replies':'В ответах упоминаются и принятие, и отклонение жалобы.',
    'prefix_mismatch':'Префикс темы расходится с текстом ответа. Проверьте историю изменений.',
    'penalty_assessment':'Наказание названо и обоснованным, и ошибочным.',
    'possible_reversal':'Есть упоминания об обоснованности и снятии наказания. Проверьте, был ли пересмотр и о том ли наказании идёт речь.',
    'partial_and_rejected':'Есть упоминания о частичном удовлетворении и отказе.',
    'representation_mismatch':'В тексте ответа или его HTML-версии обнаружены несовместимые формулировки.',
    'duration_representation_mismatch':'В двух представлениях одного сообщения указаны разные сроки наказания. Проверьте первоисточник.',
    'timeline_truncated':'Хронология показана не полностью. Есть дополнительные сообщения, результат требует проверки.',
    'thread_status_changed':'Статус темы изменился между проверками.'}
   for check in case.get('review_checks',[]):
    if check['reason'] not in labels:continue
    links=[safe_link(p['url'],('Исходное заявление от ' if p['role']=='original_statement' else 'Ответ от ')+p['source_date']) for p in case['posts'] if p['source_token'] in check['source_tokens']]
    page+='<p>'+E(labels[check['reason']])+' '+' · '.join(links)+'</p>'
  change=case.get('selected_reply_change')
  if change:
   labels={'accepted_mentioned':'жалоба принята','approved_mentioned':'жалоба одобрена','rejected_mentioned':'жалоба отклонена','denied_mentioned':'отказано','penalty_correct':'наказание названо обоснованным','penalty_removed':'упомянуто снятие наказания','penalty_error':'наказание названо ошибочным','staff_action':'упомянуты меры в отношении администратора','review_closed':'рассмотрено','partial':'частичное решение','procedural_review':'процедурный статус','review_no_violation':'нарушений не выявили'}
   def fmt(rows):return ', '.join(labels[x['value']] for x in rows if x.get('value') in labels) or 'Однозначная формулировка не выделена'
   page+='<section class=warning><h2>Ответ изменился</h2><p class=meta>Два наблюдения одного поста. Предыдущий текст не сохранён; ссылка ведёт на текущий первоисточник. Это не подтверждённый окончательный пересмотр.</p>'
   page+='<p><b>Было (наблюдение):</b> '+E(fmt(change['before']))+'</p><p><b>Стало (наблюдение):</b> '+E(fmt(change['after']))+'</p><p>'+safe_link(change['url'],'Открыть текущий ответ')+'</p></section>'
  page+='<section><details><summary>Хронология наблюдавшихся сообщений темы</summary><p class=meta>Это отдельные утверждения источников, а не установленное нарушение или окончательный вердикт. Полномочия автора не подтверждены.</p>'
  page+='<p class=badge>'+('Тема закрыта' if case['thread_closed'] else 'Тема не подтверждена закрытой')+'</p>'
  prefix={'approved':'Одобрено','accepted':'Принято','rejected':'Отказано / отклонено','reviewed':'Рассмотрено'}.get(case['listing_prefix_signal'])
  if prefix:page+='<p class=meta>Наблюдаемый префикс темы: '+E(prefix)+' (не независимое решение).</p>'
  kinds={'outcome_phrase_mentioned':'Формулировка исхода','administrative_statement_mentioned':'Утверждение о действии','penalty_duration_mentioned':'Срок наказания в тексте','rule_reference_mentioned':'Упомянутый пункт','game_amount_mentioned':'Сумма в тексте','auction_stake_mentioned':'Ставка'}
  values={'accepted_mentioned':'жалоба принята','rejected_mentioned':'жалоба отклонена','denied_mentioned':'отказано','approved_mentioned':'одобрено','auction_finished_mentioned':'аукцион завершён','penalty_correct':'наказание названо корректным','penalty_removed':'наказание названо снятым','staff_action':'упомянуто действие в отношении администратора','review_closed':'рассмотрено / закрыто','penalty_error':'наказание названо ошибочным','review_no_violation':'в ответе сказано, что нарушений не выявлено','partial':'частичное решение','procedural_review':'процессуальный статус, не решение по существу'}
  for post in case['posts']:
   name='Исходное заявление' if post['role']=='original_statement' else 'Выбранный ответ' if post['selected_reply'] else 'Другой наблюдавшийся ответ'
   page+='<article><b>'+E(name)+'</b> · '+safe_link(post['url'],'Первоисточник')+'<p class=meta>'+E(post['source_date'])+' · одно сообщение, не независимое подтверждение</p>'
   for fact in post['facts']:page+='<p>'+E(kinds.get(fact['kind'],'Сведение'))+': '+E(values.get(fact['value'],fact['value']))+'</p>'
   if not post['facts']:page+='<p class=meta>Нет однозначно извлечённых сведений.</p>'
   page+='</article>'
  page+='</details></section>'
 if brief.get('forum_source_statements'):
  page+='<section><details><summary>Извлечённые сведения из форума</summary><p class="meta">Слова одного исходного сообщения, сверены по двум представлениям текста. Не подтверждают нарушение, решение или полномочия автора.</p>'
  roles={'original_statement':'Исходное заявление','reply_statement':'Наблюдавшийся ответ','auction_result_statement':'Пост с итогом аукциона'}
  labels={'game_amount_mentioned':'Упомянута сумма','penalty_duration_mentioned':'Упомянут срок наказания','rule_reference_mentioned':'Упомянут пункт правил','outcome_phrase_mentioned':'Формулировка исхода','auction_stake_mentioned':'Упомянута ставка','administrative_statement_mentioned':'Утверждение о действии / статусе'}
  for record in brief['forum_source_statements']:
   page+='<article><b>'+E(roles.get(record['role'],'Сообщение'))+'</b> · '+safe_link(record['url'],'Первоисточник')+'<p class="meta">'+E(record.get('source_date') or 'Дата неизвестна')+' · роль автора не подтверждена</p>'
   for fact in record['facts']:
    values={'accepted_mentioned':'жалоба принята','rejected_mentioned':'жалоба отклонена','denied_mentioned':'отказано','approved_mentioned':'одобрено','auction_finished_mentioned':'аукцион завершён','partial':'частичное решение','procedural_review':'процессуальный статус','penalty_correct':'наказание названо корректным','penalty_removed':'наказание названо снятым','staff_action':'упомянуто действие в отношении администратора','review_closed':'рассмотрено / закрыто','penalty_error':'наказание названо ошибочным','review_no_violation':'в ответе сказано, что нарушений не выявлено'}
    page+='<p>'+E(labels.get(fact.get('kind'),'Сигнал'))+': '+E(values.get(fact.get('value'),fact.get('value','')).replace('currency_unspecified_dollar_symbol','валюта не уточнена ($)'))+'</p>'
   if not record['facts']:page+='<p class="meta">Точные структурированные сведения не извлечены.</p>'
   page+='</article>'
  page+='</details></section>' 
 if brief.get('forum_recheck_pending') or brief.get('prior_forum_observations'):
  page+='<section class="warning"><h2>Предыдущие наблюдения форума</h2><p class="meta">История ранее полученных сведений. Не текущий ответ и не подтверждение решения.</p>'
  if brief.get('forum_recheck_pending'):page+='<p class="badge">Ожидает повторной проверки</p>'
  for previous in brief.get('prior_forum_observations',[])[:5]:
   page+='<article><b>Ревизия '+E(str(previous['source_revision']))+' · историческая</b><p>'+E(previous.get('thread_status') or 'Статус неизвестен')+'</p><p>'+E(previous.get('reply_label') or 'Ответ не наблюдался')+' · '+E(previous.get('reply_date') or 'Дата неизвестна')+'</p>'
   if previous.get('reply_url'):page+=safe_link(previous['reply_url'],'Ранее наблюдавшийся ответ')
   page+='</article>'
  page+='</section>' 
 page+=editorial_original_context_html(brief.get('original_statement_context'))
 model_preview=E('/editorial-model-preview?'+urllib.parse.urlencode(dict(id=brief['event_id'],revision=brief['revision'])))
 state=brief.get('model_state',{})
 enabled=state.get('configuration')=='configured'
 note='Фоновый обработчик использует только обезличенный пакет; открытие этой карточки не вызывает модель.' if enabled else 'Внешние модели не вызываются, платные запросы выключены.'
 page+=f'<section><details><summary>ИИ-редактор · подсказки</summary><p class=meta>Локальный обезличенный пакет: только тип события, темы, статус проверки и условные ссылки S1/S2. {E(note)}</p><a class=button href="{model_preview}">Посмотреть пакет для классификатора (JSON)</a>'
 suggestions=brief.get('model_suggestions',[])
 if not suggestions:page+='<p class=meta>Нет актуальной рекомендации для этой версии.</p>'
 for model in suggestions:
  label={'cheap':'GLM · первый проход','verify':'Gemini · второй проход'}.get(model.get('stage'),'Модель')
  pr={'low':'Низкий','normal':'Обычный','high':'Высокий'}.get(model.get('priority'),'—')
  acts={'review_original':'Читать оригинал','review_authority':'Проверить полномочия','review_date':'Проверить дату','check_scope':'Проверить сервер','check_conflict':'Разобрать противоречие','find_primary':'Найти первичный источник','review_video':'Посмотреть видео'}
  page+='<article><b>'+E(label)+'</b><p>Приоритет проверки: '+E(pr)+' · Тема: '+E(model.get('topic','—'))+'</p><p>'+E(acts.get(model.get('action'),'Проверить вручную'))+' · Условные источники: '+E(', '.join(model.get('refs',[])))+'</p><small>Это рекомендация редактору, не доказательство.</small></article>'
 page+='</details></section>' 

 page+='<section id=checklist><h2>Чек-лист редактора</h2><p><a class=jump href="#evidence">К первоисточникам ↓</a></p><p class=meta>Отмечайте только лично проверенные пункты. При изменении источника отметки не переносятся. Даже полностью проверенный чек-лист не является разрешением на публикацию.</p>'
 checks=brief.get('checklist',[])
 count=sum(x['state']=='checked' for x in checks)
 page+=f'<p><b>{count} из {len(checks)} отмечено</b> · '+('Ручной чек-лист завершён' if brief.get('checklist_complete') else 'Проверка продолжается')+'</p>'
 page+=f'<progress aria-label="Прогресс проверки" max="{max(1,len(checks))}" value="{count}"></progress>'
 for check in checks:
  labels={'pending':'Не проверено','checked':'Проверено вручную','blocked':'Есть препятствие'}
  state=check['state'] if check['state'] in labels else 'pending'
  page+='<article><b>'+E(check['label'])+'</b><br><span class="check-state '+state+'">'+E(labels[state])+'</span>'
  if csrf:
   page+=f'<form method=post action="/editorial-check"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=check_id value="{E(check["id"])}">'
   actions=[('checked','Проверено'),('blocked','Не удалось'),('pending','Сбросить')]
   if check['id'] in ('conflict','source_missing'):actions=actions[1:]
   for val,label in actions:page+=f'<button name=state value="{val}" aria-pressed="{str(val==state).lower()}">{label}</button> '
   page+='</form>'
  page+='</article>'
 page+='</section><section id=evidence><h2>Основания · '+str(brief['source_count'])+'</h2><p><a class=jump href="#checklist">К проверке ↑</a></p>'
 if brief['truncated_sources']:page+='<p class=meta>Показаны первые 50 записей.</p>'
 for r in brief['source_records']:
  page+=f'<article><b>{E(source_types.get(r["provider"],r["provider"]))}</b> · <small class=meta>v{r["revision"]} · {E(r.get("source_date") or "Дата неизвестна")}</small><div>{safe_link(r["url"],"Оригинальный источник")}</div>'
  if r.get('official_title_date'):page+='<p class=meta>Дата обновления в заголовке: '+E(r['official_title_date'])+' · не дата публикации.</p>'
  if r.get('thread_status'):page+='<div class=meta>'+E(r['thread_status'])+'</div>'
  if r.get('reply_status'):page+='<div>'+E(r['reply_status'])+' · '+E(r.get('reply_date') or '')+' '+safe_link(r.get('reply_url'),'Открыть ответ')+'</div>'
  if r.get('direct_result'):
   result=r['direct_result'];page+=f'<div class=meta>Данные прямого поста, не подтверждённый итог: {E(result.get("amount") or "сумма неизвестна")} {E(result.get("currency") or "валюта неизвестна")} · полномочия автора не проверены.</div>'
  if r.get('discovered_sections'):page+='<div class=meta>Разделы обнаружения: '+E(', '.join(r['discovered_sections']))+'</div>'
  if r.get('category_lookup'):
   c=r['category_lookup'];page+='<div class=meta>Прямая категория API: '+E(c.get('server') or 'не определена')+' · ID '+E(c.get('node_id') or '—')+'; это дополнительная проверка, не решение по событию.</div>'
  page+='</article>'
 page+='</section>'+editorial_manual_auction_html(brief,csrf)+editorial_manual_complaint_html(brief,csrf)
 context=E('/editorial-video-context?'+urllib.parse.urlencode(dict(id=brief['event_id'],revision=brief['revision'])))
 page+=f'<section id=video-context><details><summary>Видео по теме</summary><p class=meta>Поиск в уже собранных названиях YouTube и RUTUBE по игровым темам, серверным меткам и датам. Не просмотр содержимого и не фактчек.</p><a class=button href="{context}">Найти видеоматериалы</a></details></section>'
 page+='<section id=telegram-pointers><h2>Публикации Telegram</h2><p class=meta>Добавляйте только известную публикацию из подключённого публичного канала. Ссылка не подтверждает событие. Текст, вложения и авторы не экспортируются.</p>'
 if brief['event_id'].startswith('forum:'):
  href=E('/editorial-tg-reference?'+urllib.parse.urlencode(dict(id=brief['event_id'],revision=brief['revision'])))
  page+=f'<p><a class=button href="{href}">Найти прямые ссылки на форуме в Telegram</a></p>'
 for row in brief.get('telegram_pointers',[]):
  url=row['url'];current=row['current']
  page+='<article><b>'+('Актуальная ручная ссылка' if current else 'Устарела — перепроверить или убрать')+'</b><br>'
  if current and re.fullmatch(r'https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}',url):page+=f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(url)}</a><div class=meta>Публикация: {E(row["publication_date"])} · ревизия {row["message_revision"]}</div>'
  else:page+='<span class=meta>'+E(url)+'</span>'
  if csrf:page+=f'<form method=post action="/editorial-tg"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=url value="{E(url)}"><button name=action value=remove>Убрать ссылку</button></form>'
  page+='</article>'
 if not brief.get('telegram_pointers'):page+='<p class=meta>Пока нет вручную добавленных публикаций.</p>'
 if csrf:
  page+='<details><summary>Добавить ссылку на публикацию</summary>'
  page+=f'<form method=post action="/editorial-tg" style="display:block"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><label>Ссылка <input name=url type=url maxlength=80 placeholder="https://t.me/channel/123" required style="width:100%;margin:8px 0;padding:9px;border-radius:6px;border:1px solid #465b7b;background:#111720;color:#e8edf7"></label><label style="display:block;margin-bottom:8px"><input type=checkbox name=confirmed value=1 required> Проверил оригинал и связь с этой карточкой</label><button name=action value=add>Добавить</button></form><p class=meta>Если сообщение изменено, удалено или вышло из локальной горячей истории, связь перестаёт считаться актуальной. Закрытые группы и ссылки-приглашения не принимаются.</p></details>'
 page+='</section><section id=related><h2>Связанные события</h2><p class=meta>Ручные связи между отдельными публичными игровыми событиями. Не объединяют утверждения, не являются независимым подтверждением и не снимают конфликт.</p>'
 relations={'context':'Контекст','followup':'Продолжение истории','discrepancy':'Расхождение'}
 for r in brief.get('related_events',[]):
  related_href=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=r['other_event_id'],revision=r['other_revision']))) if r['other_revision'] else ''
  title=E(r.get('headline_as_source_label') or r['other_event_id'])
  page+='<article><b>'+E(relations.get(r['relation'],r['relation']))+'</b> · '+E('Входящая' if r['direction']=='incoming' else 'Исходящая')+' · '+E('Текущая ручная связь' if r['current'] else 'Устарела — перепроверить')+'<br>'
  page+=f'<a href="{related_href}">{title}</a>' if related_href else title
  page+='<div class=meta>'+E(r['other_event_id'])+' · ревизия связи '+E(r['linked_revision'])+'</div>'
  if csrf:page+=f'<form method=post action="/editorial-relation"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=link_id value="{r["id"]}"><button name=action value=remove>Убрать связь</button></form>'
  page+='</article>'
 if not brief.get('related_events'):page+='<p class=meta>Нет вручную связанных событий.</p>'
 choices={}
 for r in brief.get('related_events',[]):
  if r['current'] and r['other_revision']:choices[r['other_event_id']]=r
 if choices:
  page+='<article><h3>Собрать пакет для редакции</h3><p class=meta>Выберите до четырёх связанных событий. Это только подборка оснований для проверки, не объединение фактов.</p>'
  page+=f'<form method=get action="/editorial-packet" style="display:block"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}">'
  for other,r in choices.items():
   page+=f'<label style="margin:8px 0"><input type=checkbox name=include value="{E(other)}@{r["other_revision"]}"> {E(r.get("headline_as_source_label") or other)}</label>'
  page+='<button>Открыть пакет</button></form></article>'

 if csrf:
  page+='<h3>Найти другую карточку</h3>'
  page+=f'<form method=get action="/editorial-brief"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><label>Тема или ID<input name=find minlength=3 maxlength=120 value="{E(find)}" placeholder="Например, аукцион отеля" required></label><button>Найти</button></form>'
  if find and not related_options:page+='<p class=meta>Не найдено доступных карточек.</p>'
  for option in related_options or []:
   href=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=option['id'],revision=option['revision'])))
   page+=f'<article><a target="_blank" rel="noopener noreferrer" href="{href}">{E(option["title_as_source_label"])}</a><div class=meta>{E(option["scope"] or "Общее")} · {E(option["id"])} · v{option["revision"]} · {E(option["verification"])}</div>'
   page+=f'<form method=post action="/editorial-relation"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><input type=hidden name=target_id value="{E(option["id"])}"><input type=hidden name=target_revision value="{option["revision"]}"><label>Тип<select name=relation>'
   page+=''.join(f'<option value="{k}">{E(v)}</option>' for k,v in relations.items())+'</select></label><label><input type=checkbox name=confirmed value=1 required> Сверил обе карточки и оригиналы</label><button name=action value=add>Связать</button></form></article>'
  page+='<details><summary>Связать вручную по ID</summary>'
  page+=f'<form method=post action="/editorial-relation"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(brief["event_id"])}"><input type=hidden name=revision value="{brief["revision"]}"><label> ID другой карточки <input name=target_id placeholder="forum:123" required maxlength=36></label><label> Ревизия <input name=target_revision type=number min=1 max=2147483647 required></label><label> Тип <select name=relation>'
  page+=''.join(f'<option value="{k}">{E(v)}</option>' for k,v in relations.items())+'</select></label><label><input type=checkbox name=confirmed value=1 required> Сверил обе карточки и оригиналы</label><button name=action value=add>Связать</button></form></details>'
 page+='</section><footer>Бриф сформирован локально, без моделей и отправки данных сторонним службам. Отметки подтверждения источников относятся к этой ревизии.</footer></main></body></html>'
 return page



def knowledge_fact_html(fact):
 fk=fact.get('kind');v=fact.get('value','');q=fact.get('qualifier')
 if not isinstance(v,str):return ''
 if fk=='video_pointer' and re.fullmatch(r'https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}',v):
  states={'indexed_metadata_only':'найдено в индексе, содержимое не проверено','citation_only':'только ссылка, ещё нет локальных метаданных','metadata_stale':'метаданные устарели','not_eligible':'источник не активен или отклонён'}
  return '<p><a target="_blank" rel="noopener noreferrer" href="'+E(v)+'">Видео, указанное в объявлении</a> · '+E(states.get(fact.get('index_state'),'содержание не проверено'))+'</p>'
 if fk=='official_article_reference' and re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+',v):
  return '<p><a target="_blank" rel="noopener noreferrer" href="'+E(v)+'">Прямая ссылка на официальную статью</a></p>'
 if fk in ('official_post_reference','official_correction_reference') and re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',v):
  return '<p><a target="_blank" rel="noopener noreferrer" href="'+E(v)+'">'+('Указанный источник исправления' if fk=='official_correction_reference' else 'Прямая ссылка на объявление')+'</a> · не доказательство замены прежнего факта</p>'
 if fk=='bonus_rule':
  try:
   rule=json.loads(v);x=rule['multiplier'];conditions=rule['conditions']
   if type(x) is not int or not 2<=x<=99 or not isinstance(conditions,dict):return ''
   labels={'account_older_than_days':'аккаунт старше, дн.','level_at_least':'уровень от','inactive_days_mentioned':'не заходил, дн.'}
   if not conditions or any(k not in labels or type(n) is not int or not 1<=n<=99999 for k,n in conditions.items()):return ''
   return '<p><b>×'+str(x)+'</b> · '+E('; '.join(labels[k]+': '+str(n) for k,n in conditions.items()))+' <small>(условия в одном фрагменте)</small></p>'
  except (ValueError,TypeError,KeyError):return ''
 labels={'channel_promo_teaser_level':'Обещан промокод за уровень канала','channel_promo_release_level':'Источник объявил достижение уровня канала','promo_code_issued':'Прямо объявленный промокод (действие не проверено)','game_event_name':'Название','reward_vehicle_mentioned':'Заявленная награда','multiplier':'Множитель','duration_mentioned':'Длительность','date_mentioned':'Дата','announced_start_date':'Анонсирована дата старта','announced_end_date':'Анонсирована дата окончания','stage_signal':'Сигнал стадии','level_threshold_mentioned':'Уровень от','account_age_days_mentioned':'Аккаунт старше, дн.'}
 if fk not in labels:return ''
 stage={'start_mentioned':'начало','announcement_mentioned':'анонс','reminder_mentioned':'напоминание','extension_mentioned':'продление','end_mentioned':'завершение'}
 display=stage.get(v,v).replace(':days',' дн.').replace(':hours',' ч.').replace(':weeks',' нед.')
 if q=='year_unspecified':display=display.removeprefix('--')+' (год не указан)'
 return '<span class=tag>'+E(labels[fk])+': '+E(('до ' if q=='up_to_mentioned' else '')+display)+'</span>'

def editorial_official_tg_html(result,csrf=None):
 tags={'all':'Все','update':'Обновления','operations':'Работа сервера','event':'События','economy':'Экономика / предметы','other':'Другое'}
 def href(topic,p=1,days=None):
  return E('/editorial-official-tg?'+urllib.parse.urlencode(dict(topic=topic,p=p,days=days or result['window_days'])))
 page="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Официальные объявления</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:980px;padding:24px;margin:auto}a{color:#a7c5ff}a.button,button.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px;color:#e8edf7;cursor:pointer}nav{display:flex;flex-wrap:wrap;gap:8px}h1{font-size:clamp(23px,4vw,36px)}h2{font-size:20px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}.stat{padding:10px;border:1px solid #30394c;border-radius:8px}.stat b{font-size:22px;display:block}.active{border-color:#7ea9fa}article{padding:14px 0;border-bottom:1px solid #30394c}article:last-child{border:0}.tag{display:inline-block;background:#293752;border-radius:20px;padding:2px 8px;margin:2px 5px 2px 0;font-size:12px;color:#c1d5ff} @media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>"""
 page+='<nav><a class=button href="/?page=editorial">← Редакция</a></nav><h1>Первичные объявления Arizona RP</h1><p class=meta>Отдельная лента из уже собранного официального публичного канала. Темы определены простыми словарями, дата — публикации, а не самого события. Одинаковая формулировка считается один раз. Не публикуется автоматически, проверяйте оригинал.</p>'
 # Only fixed diagnostic labels are shown; no source account data.
 reasons={'removed':'Источник исключён','source_missing':'Источник отсутствует в сборщике','ambiguous_source':'Неоднозначная запись источника','no_success':'Нет успешного опроса','peer_missing_or_invalid':'Канал пока не разрешён в публичный peer','not_observed':'Нет наблюдения канала','username_mismatch':'Имя канала не совпало','not_public_broadcast':'Публичная вещательная лента не подтверждена','catalog_missing':'Нет записи в каталоге','catalog_invalid':'Некорректная запись каталога','catalog_policy':'Политика каталога не позволяет редакционную обработку','peer_changed':'Изменился идентификатор канала — нужна повторная проверка','resolution_failed':'Не удалось подтвердить канал через Telegram','observation_expired':'Истёк срок наблюдения публичного имени','unresolved':'Условия доступа не выполнены'}
 if not result['available']:return page+'<section><b>Официальная лента недоступна.</b><p>'+E(reasons.get(result.get('availability_reason'),'Нет безопасного наблюдения'))+'. Новых запросов не производилось. <a href="https://t.me/arizona_rpcom" target="_blank" rel="noopener noreferrer">Официальный канал</a></p></section></main></body></html>'
 if result.get('stories'):
  page+='<section id=story-proposals><h2>Связные истории · предложения редакции</h2><p class=meta>Совпадение названия и близкие даты либо штатный ответ на обещание промокода. Один первоисточник, не доказательство события; не публикуется автоматически.</p>'
  for story in result['stories'][:10]:
   page+='<article><h2>'+E(story['title'])+'</h2><p class=meta>Интерес: '+str(int(story['interest']))+'/100 · текущие публикации: '+str(int(story['current_sources']))+' · исторические: '+str(int(story['historical_sources']))+'</p>'
   state_labels={'new':'Не оценено','interesting':'В редакционную очередь','dismissed':'Отклонено редактором','stale':'Нужна повторная сверка'}
   page+='<p class=meta>Решение редактора: '+E(state_labels.get(story.get('review_state'),'Не оценено'))+'</p>'
   def review_form(action,label,doc=None):
    if not csrf or not story.get('review_token'):return ''
    hiddens={'csrf':csrf,'story_id':story['story_id'],'review_token':story['review_token'],'action':action}
    if doc:hiddens['doc_id']=doc
    return '<form method=post action="/knowledge-story-review" style="display:inline-block;margin:4px">'+''.join('<input type=hidden name="'+E(k)+'" value="'+E(v)+'">' for k,v in hiddens.items())+'<button class=button type=submit>'+E(label)+'</button></form>'
   page+=review_form('interesting','В очередь')+review_form('dismissed','Отклонить')+review_form('new','Снять отметку')
   for member in story['members'][:15]:
    url=member['url']
    if not re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):continue
    page+='<p><a target="_blank" rel="noopener noreferrer" href="'+E(url)+'">Оригинал</a> · '+E(member['published_at'])+' · '+('текущая ревизия' if member['status']=='observed_current' else 'исторический снимок')+'</p>'
    page+=''.join(knowledge_fact_html(x) for x in member['facts'][:20])
    page+=review_form('exclude','Исключить из истории',member.get('doc_id'))
   for member in story.get('excluded_members',[])[:15]:
    page+='<p class=meta>Исключённый источник · '+E(member['published_at'])+'</p>'+review_form('restore','Вернуть',member.get('doc_id'))
   page+='</article>'
  page+='</section>'
 page+=f'<nav><a class=button href="{href(result["filter"],days=1)}">За сутки</a><a class=button href="{href(result["filter"],days=3)}">За 3 дня</a><a class=button href="{href(result["filter"],days=7)}">До 7 дней (частично)</a></nav><p class=meta>Только доступные локальные записи: после {int(result.get("hot_retention_days",3))} дней они обычно архивируются; полнота за неделю не гарантирована.</p><section><h2>Посты за {result["window_days"]} дн.</h2><p class=meta>Просмотрено локальных записей: {result["scanned"]} · повторов текста: {result["duplicates"]}{" · выборка ограничена 200" if result["truncated"] else ""}. Темы могут пересекаться.</p><div class=grid>'
 for k,label in tags.items():
  n=result['unique'] if k=='all' else result['topics'].get(k,0)
  active=' active' if k==result['filter'] else ''
  page+=f'<a class="stat{active}" href="{href(k)}"><small>{E(label)}</small><b>{int(n)}</b></a>'
 life=result.get('model_lifecycle',{})
 page+='</div><p class=meta>Точные текущие ревизии: '+str(int(life.get('current',0)))+' · Ожидают сверки локального снимка: '+str(int(life.get('missing',0)))+'. Актуальность проверяется в обычном цикле; без текущей ревизии платная модель не вызывается.</p></section><section><h2>Материалы для проверки</h2>'
 if not result['items']:page+='<p class=meta>Нет актуальных отобранных записей по фильтру.</p>'
 for item in result['items']:
  url=item['url']
  if not re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):continue
  choose=E('/editorial-tg-choose?'+urllib.parse.urlencode(dict(url=url)))
  page+='<article>'+''.join(f'<span class=tag>{E(tags.get(t,t))}</span>' for t in item['topics'])
  page+=f'<p><b>{E(item["teaser"] or "Открыть исходное объявление")}</b></p><p class=meta>{E(item["publication_date"])} · {("ревизия "+str(item["revision"])) if item["revision"] is not None else "локальный снимок · не перепроверен"}</p><nav><a target="_blank" rel="noopener noreferrer" href="{E(url)}">Оригинал</a>'
  if item.get('lifecycle','observed_current')=='observed_current':page+=f'<a href="{choose}">Связать с существующей карточкой</a>'
  else:page+='<span class="meta">Связь доступна после проверки источника и версии</span>'
  page+='</nav>' 
  if item.get('facts'):
   page+='<p class="meta">Извлечённые сведения из объявления (не подтверждение события)</p>'
   page+=''.join(knowledge_fact_html(fact) for fact in item['facts'][:20])
  if item.get('shadow_bonus_suggestions'):
   page+='<p class="meta">Предложения ИИ к ручной сверке. Это не установленные условия акции и не готовый материал.</p>'
   for suggestion in item['shadow_bonus_suggestions'][:4]:
    rule=suggestion.get('rule',{})
    page+=knowledge_fact_html(dict(kind='bonus_rule',value=json.dumps(dict(multiplier=rule.get('multiplier'),conditions=rule.get('conditions'))),qualifier='shadow_proposal'))
  context=item.get('model_context',{})
  if item.get('model_context_unversioned'):page+='<p class=meta>Локальный снимок: источник ожидает точной перепроверки, платный анализ исключён.</p>'
  signals={'update_mentioned':'обновление','maintenance_mentioned':'работа сервера','event_mentioned':'мероприятие','offer_mentioned':'игровая экономика','start_mentioned':'начало','end_mentioned':'завершение','reward_mentioned':'награды','discount_mentioned':'скидки'}
  labels=[signals[x] for x in context.get('signals',[]) if x in signals]
  if labels:
   page+='<p class=meta>Контекст для ИИ (упоминания, не проверенные факты): '+E(', '.join(labels))
   for metric in context.get('metrics',[]):
    val=metric.get('value')
    if metric.get('metric')=='discount_percent' and type(val) is int and 1<=val<=100:
     page+=' · скидка '+('до ' if metric.get('qualifier')=='up_to_mentioned' else '')+str(val)+'%'
   page+='</p>'
  local_angles={'read_announcement':'прочитать объявление','explain_change':'объяснить изменения','service_availability':'объяснить доступность сервера','participation':'как участвовать','economy_impact':'влияние на экономику','verify_conflict':'разобрать противоречие'}
  if item.get('local_model_angle') in local_angles:
   page+='<p class=meta>Локальная идея материала: '+E(local_angles[item['local_model_angle']])+(' · нужна модель для выбора между несколькими темами' if item.get('model_needed') else ' · платный запрос не нужен')+'</p>'
  origin=item.get('model_origin','')
  if re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',origin):page+='<p class=meta>Подсказка к <a target="_blank" rel="noopener noreferrer" href="'+E(origin)+'">первой идентичной публикации</a> · это повтор текста, не новый источник.</p>'
  for suggestion in item.get('model_suggestions',[]):
   label={'cheap':'GLM','verify':'Gemini'}.get(suggestion.get('stage'),'Модель');priority={'low':'низкий','normal':'обычный','high':'высокий'}.get(suggestion.get('priority'),'—')
   angles={'read_announcement':'прочитать объявление','explain_change':'объяснить изменения','service_availability':'объяснить доступность сервера','participation':'как участвовать','economy_impact':'влияние на экономику','verify_conflict':'разобрать противоречие'}
   page+='<p class=meta><b>'+E(label)+'</b>: приоритет проверки '+E(priority)+' · '+E(suggestion.get('topic','—'))+(' · Идея материала: '+E(angles[suggestion['angle']]) if suggestion.get('angle') in angles else '')+' · объявление не является подтверждением факта</p>'
  page+='</article>'
 total=result['total'];current=result['page'];last=max(1,(total+29)//30)
 page+=f'</section><nav><span class=meta>Материалов: {total} · страница {current} из {last}</span>'
 if current>1:page+=f'<a class=button href="{href(result["filter"],current-1)}">← Назад</a>'
 if current<last:page+=f'<a class=button href="{href(result["filter"],current+1)}">Далее →</a>'
 return page+'</nav></main></body></html>'

def editorial_youtube_citation_html(result):
 labels={'matched':'Есть текущая карточка','thread_not_in_ledger':'Тема пока вне базы событий','post_not_in_ledger':'Неизвестный пост — нужна проверка темы','event_blocked':'Карточка требует перепроверки','video_stale':'Видеозапись устарела','description_changed':'Описание требует повторной проверки','video_out_of_scope':'Неподходящий или некорректный видеоматериал','citation_invalid':'Некорректная ссылка','video_discarded':'Видео отложено','source_disabled':'Источник отключён'}
 selectable=('all','thread_not_in_ledger','post_not_in_ledger','event_blocked','matched')
 def link(key,p=1):return E('/editorial-youtube-citations?'+urllib.parse.urlencode(dict(reason=key,p=p)))
 page="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Ссылки из видео</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:980px;padding:24px;margin:auto}a{color:#a7c5ff}a.button,button.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px;color:#e8edf7;cursor:pointer}nav{display:flex;flex-wrap:wrap;gap:8px}h1{font-size:clamp(23px,4vw,36px)}h2{font-size:20px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px}.stat{padding:10px;border:1px solid #30394c;border-radius:8px}.stat b{font-size:22px;display:block}.active{border-color:#7ea9fa}article{padding:14px 0;border-bottom:1px solid #30394c}article:last-child{border:0}.tag{color:#f1c47b;font-size:12px} @media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>"""
 page+='<nav><a class=button href="/?page=editorial">← Редакция</a><a class=button href="/?page=video">Видеоразведка</a></nav><h1>Ссылки из описаний YouTube</h1><p class=meta>Очередь проверки, не доказательства. Считаются указатели из публичных описаний, а не разные новости. Для неизвестного поста тема не угадывается. Открывайте оригинал только при необходимости; автоматически ничего не запрашивается.</p><section><h2>Причины</h2><div class=grid>'
 for key,label in labels.items():
  active=' active' if key==result['filter'] else ''
  body=f'<small>{E(label)}</small><b>{int(result["counts"].get(key,0))}</b>'
  page+=f'<a class="stat{active}" href="{link(key)}">{body}</a>' if key in selectable else f'<div class=stat>{body}</div>'
 audit=result.get('audit',{})
 page+='</div></section><section><h2>Проверка категорий</h2><p class=meta>Только точные темы из игровых видео опубликованных за последние 90 дней. Проверяется категория, а не тело сообщения; автоматически карточка не создаётся.</p>'
 page+=f'<p>Подходящих уникальных тем: {int(audit.get("eligible_threads",0))} · ожидают: {int(audit.get("due_threads",0))} · запросов за 24 часа: {int(audit.get("calls_24h",0))}/{int(audit.get("max_24h",8))}</p>'
 if audit.get('states'):
  labels_a={'mapped_complaint':'Раздел жалоб','mapped_auction':'Раздел аукционов','mapped_other':'Другой известный раздел','unmapped':'Неизвестный раздел','ambiguous':'Неоднозначный раздел','unavailable':'Недоступно','access_denied':'Нет доступа','schema_unknown':'Неизвестный ответ','retry':'Повторить позже','rate_limited':'Пауза API'}
  page+='<p class=meta>'+E(' · '.join(labels_a.get(k,k)+': '+str(v) for k,v in sorted(audit['states'].items())))+'</p>'
 page+='</section><nav>'
 for key in selectable:
  page+=f'<a class=button href="{link(key)}">{E("Все доступные" if key=="all" else labels[key])}</a>'
 page+='</nav><section><h2>Оригиналы для проверки</h2>'
 if not result['items']:page+='<p class=meta>Нет актуальных ссылок для этого фильтра. Проверка описаний продолжается штатно.</p>'
 for item in result['items']:
  video=item['video_url'];forum=item['forum_url']
  if not re.fullmatch(r'https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}',video) or not re.fullmatch(r'https://forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/)',forum):continue
  audit_item=item.get('category_audit')
  audit_text=''
  if audit_item:
   category_labels={'mapped_complaint':'Раздел жалоб','mapped_auction':'Раздел аукционов','mapped_other':'Другой известный раздел','unmapped':'Раздел не сопоставлен','ambiguous':'Раздел неоднозначен','unavailable':'Недоступно','access_denied':'Нет доступа','schema_unknown':'Неизвестный ответ','retry':'Повторить позже','rate_limited':'Пауза API'}
   audit_text='<p class=meta>Категория: '+E(category_labels.get(audit_item['state'],'Нужна проверка'))+(' · '+E(audit_item['server']) if audit_item.get('server') else '')+' · не подтверждение содержания</p>'
  page+=f'<article><div class=tag>{E(labels.get(item["status"],"Нужна проверка"))}</div><b>{E(item["title_as_source_label"])}</b><p class=meta>Дата видео: {E(item["video_date"] or "неизвестна")} · ссылка на {"тему" if item["thread_id"] else "пост"}</p>{audit_text}<nav><a target="_blank" rel="noopener noreferrer" href="{E(video)}">Открыть видео</a><a target="_blank" rel="noopener noreferrer" href="{E(forum)}">Открыть форум</a></nav></article>'
 total=result['total'];current=result['page'];last=max(1,(total+29)//30)
 page+=f'</section><nav><span class=meta>Ссылок: {total} · страница {current} из {last}</span>'
 if current>1:page+=f'<a class=button href="{link(result["filter"],current-1)}">← Назад</a>'
 if current<last:page+=f'<a class=button href="{link(result["filter"],current+1)}">Далее →</a>'
 return page+'</nav></main></body></html>'

def editorial_video_context_html(item):
 href=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=item['event_id'],revision=item['revision'])))
 export=E('/editorial-video-context?'+urllib.parse.urlencode(dict(id=item['event_id'],revision=item['revision'],format='json')))
 page="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Видеоматериалы</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:900px;padding:24px;margin:auto}a{color:#a7c5ff}a.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px}nav{display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between}h1{font-size:clamp(23px,4vw,36px)}h2{font-size:20px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.warning{border-left:4px solid #f1c47b}article{padding:14px 0;border-bottom:1px solid #30394c}article:last-child{border:0}.tag{display:inline-block;border:1px solid #42536c;color:#b9c9e2;border-radius:20px;padding:3px 9px;margin:3px 4px 3px 0;font-size:12px}@media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>"""
 page+=f'<nav><a class=button href="{href}">← К карточке</a><a class=button href="{export}">JSON подборки</a></nav><h1>Видеоматериалы по теме</h1><p class=meta>{E(item["event_id"])} · ревизия {item["revision"]}</p><h2>{E(item["title_as_source_label"])}</h2><section class=warning><b>Кандидаты, не подтверждение</b><p>Это подборка по названиям и датам публикаций, а не анализ видеоряда. Откройте оригинал и проверьте контекст. Ничего не прикрепляется автоматически.</p><p class=meta>Просканировано {item["scanned"]} записей в окне ±14 дней · 0 внешних запросов.</p></section>'
 if item.get('truncated_scan'):page+='<p class=meta>Выборка ограничена 4 000 записей.</p>'
 messages={'event_conflict_or_unavailable':'Карточка содержит расхождение или недоступна. Сначала проверьте основания.','no_gameplay_topic':'Недостаточно конкретной игровой тематики для строгого автоматического поиска.','event_date_unknown':'Неизвестна дата источника события. Автоматический поиск по датам пропущен.','ambiguous_server':'Серверные метки расходятся. Сначала уточните сервер.','no_strict_match':'Ни одного достаточно точного совпадения. Попробуйте обычный поиск видео.'}
 if 'exact_references' in item:
  page+='<section><h2>Прямые ссылки в описаниях YouTube</h2><p class=meta>В уже проверенном публичном описании была ссылка на ту же тему, известный пост или официальную статью. Это не просмотр видео, не независимое подтверждение. Текст описания не хранится.</p>'
  if not item['exact_references']:page+='<p class=meta>В актуальной выборке пока нет прямых ссылок; проверка описаний идёт при штатном опросе.</p>'
  for row in item['exact_references']:
   vid=row['id'];url=row['url']
   if not re.fullmatch('[A-Za-z0-9_-]{11}',vid) or url!='https://www.youtube.com/watch?v='+vid:continue
   text='Ссылка на официальный источник' if row.get('kind')=='official_source_pointer' else 'Ссылка на известный пост' if row['known_post_ids'] else 'Ссылка на ту же тему'
   link=E('/?'+urllib.parse.urlencode(dict(page='video',q=vid)))
   page+=f'<article><p class=meta>YouTube · {E(text)} · {E(row["publication_date"])}</p><a target="_blank" rel="noopener noreferrer" href="{E(url)}"><b>{E(row["title_as_source_label"])}</b></a>'
   if row['known_post_ids']:page+='<p class=meta>Посты: '+E(', '.join(row['known_post_ids']))+'</p>'
   stamp=datetime.datetime.fromtimestamp(row['checked'],datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
   page+='<p class=meta>Описание проверено: '+E(stamp)+'</p>'
   page+=f'<p><a class=button href="{link}">В очередь видео →</a></p></article>'
  page+='</section>'
 page+=f'<section><h2>Кандидаты · {len(item["candidates"])}</h2>'
 if item.get('reason'):page+='<p class=meta>'+E(messages.get(item['reason'],'Нет кандидатов.'))+'</p>'
 for row in item['candidates']:
  provider,remote,url=row['provider'],row['id'],row['url'];safe=(provider=='youtube' and re.fullmatch(r'[A-Za-z0-9_-]{11}',remote) and url=='https://www.youtube.com/watch?v='+remote) or (provider=='rutube' and re.fullmatch(r'[a-f0-9]{32}',remote) and url=='https://rutube.ru/video/'+remote+'/')
  if not safe:continue
  link=E('/?'+urllib.parse.urlencode(dict(page='video',q=remote)))
  page+=f'<article><p class=meta>{E("YouTube" if provider=="youtube" else "RUTUBE")} · публикация {E(row["publication_date"])}</p><a target="_blank" rel="noopener noreferrer" href="{E(url)}"><b>{E(row["title_as_source_label"])}</b></a><p>'
  page+=''.join('<span class=tag>'+E(t)+'</span>' for t in row['topics'])
  if row['server_label_match']:page+='<span class=tag>Совпадение серверной метки</span>'
  if row['kind_match']:page+='<span class=tag>Тип события</span>'
  page+=f'</p><p class=meta>Расстояние между датами источников: около {row["date_distance_days"]} дн.</p><a class=button href="{link}">В очередь видео →</a></article>'
 page+='</section><a class=button href="/?page=video">Обычный поиск видео</a></main></body></html>'
 return page

def editorial_tg_reference_html(item):
 back=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=item['event_id'],revision=item['revision']))+'#telegram-pointers')
 page='<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Цитирование форума</title><style>*{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:950px;padding:24px;margin:auto}a{color:#a7c5ff;overflow-wrap:anywhere}a.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0}.meta{color:#a1aec4;font-size:13px}article{padding:10px 0;border-bottom:1px solid #30394c}article:last-child{border:0}@media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>'
 page+=f'<a class=button href="{back}">← К карточке</a><h1>Публикации со ссылкой на форум</h1><section><b>{E(item["title_as_source_label"])}</b><p class=meta>Только уже собранные публичные публикации. Совпадение ссылки не доказывает независимого подтверждения или истинности события.</p><p>Проверено {item["scanned"]} сообщений из {item["channels"]} каналов, в пределах 30 дней и максимум 4000 последних ID сообщений, распределённых между каналами.</p></section><section>'
 if item.get('reason')=='resource_guard':page+='<p>Поиск отложен: ограничение ресурсов сервера.</p>'
 elif not item['candidates']:page+='<p class=meta>Прямых ссылок в проверенной выборке не найдено. Это не означает, что другие источники не обсуждали событие.</p>'
 for row in item['candidates']:
  url=row['url'];label='Ссылка на известный пост' if row['known_post_ids'] else 'Ссылка на ту же тему'
  if not re.fullmatch(r'https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}',url):continue
  choose=E('/editorial-tg-choose?'+urllib.parse.urlencode(dict(url=url,q=item['event_id'])))
  page+=f'<article><b>{E(label)}</b> · <small class=meta>{E(row["publication_date"])}</small><p><a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(url)}</a></p>'
  if row['known_post_ids']:page+='<p class=meta>Посты: '+E(', '.join(row['known_post_ids']))+'</p>'
  page+='<p class=meta>Уже связана вручную</p>' if row['already_linked'] else f'<a class=button href="{choose}">Проверить и связать вручную</a>'
  page+='</article>'
 if item.get('matches_truncated') or item.get('channels_truncated'):page+='<p class=meta>Выдача ограничена, возможны другие совпадения.</p>'
 return page+'</section></main></body></html>'

def editorial_tg_choose_html(item,csrf):
 url=item['url'];query=item['query'];page="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Связать публикацию</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:850px;padding:24px;margin:auto}a{color:#a7c5ff}a.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px}h1{font-size:clamp(23px,4vw,36px)}h2{font-size:20px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.warning{border-left:4px solid #f1c47b}label{display:block;margin:10px 0}input[type=search]{width:100%;margin:8px 0;padding:10px;color:#e8edf7;background:#111720;border:1px solid #465b7b;border-radius:7px}button{background:#27344e;border:1px solid #465b7b;border-radius:8px;color:#e8edf7;padding:9px 14px;cursor:pointer}article{padding:10px 0;border-bottom:1px solid #30394c}article:last-child{border:0}@media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>"""
 page+=f'<a class=button href="/?page=feed">← К сообщениям</a><h1>Связать публикацию с событием</h1><section><p class=meta>Telegram · локально наблюдённая публичная публикация · ревизия {item["message_revision"]}</p><a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(url)}</a><p class=meta>Дата публикации: {E(item["publication_date"])}</p><p>Откройте оригинал и убедитесь, что материал относится к выбранному событию.</p></section>'
 page+='<section><h2>Найти редакционную карточку</h2><p class=meta>Поиск по теме или ID. Совпадение текста названия не доказывает связь.</p>'
 page+=f'<form method=get action="/editorial-tg-choose"><input type=hidden name=url value="{E(url)}"><label>Тема события или ID<input type=search name=q value="{E(query)}" placeholder="Например, аукцион отеля" minlength=3 maxlength=120 required></label><button>Найти</button></form></section>'
 if len(query)>=3:
  page+='<section><h2>Результаты поиска</h2>'
  if not item['candidates']:page+='<p class=meta>Актуальных карточек не найдено.</p>'
  names={'needs_review':'Нужна проверка','reply_available':'Есть ответ','same_post_agreement':'Поля двух методов совпали','conflict':'Расхождение','official_reference':'Официальная ссылка','secondary_reference':'Вторичный источник'}
  for row in item['candidates']:
   link=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=row['event_id'],revision=row['revision'])))
   page+=f'<article><a target="_blank" rel="noopener noreferrer" href="{link}"><b>{E(row["title_as_source_label"])}</b></a><p class=meta>{E(row["scope"] or "Общее")} · {E(row["event_id"])} · v{row["revision"]} · {E(names.get(row["verification"],row["verification"]))}</p>'
   page+=f'<form method=post action="/editorial-tg"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=id value="{E(row["event_id"])}"><input type=hidden name=revision value="{row["revision"]}"><input type=hidden name=url value="{E(url)}"><input type=hidden name=message_revision value="{item["message_revision"]}"><label><input type=checkbox name=confirmed value=1 required> Проверил оригинал и связь</label><button name=action value=add>Прикрепить к карточке</button></form></article>'
  page+='</section>'
 return page+'</main></body></html>'

def editorial_packet_html(packet,selected):
 params=[('id',packet['anchor_event_id']),('revision',packet['anchor_revision']),*[( 'include',v) for v in selected],('format','json')]
 export=E('/editorial-packet?'+urllib.parse.urlencode(params))
 back=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=packet['anchor_event_id'],revision=packet['anchor_revision'])))
 page="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Пакет событий</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10131a;color:#e8edf7;font:15px system-ui;line-height:1.55}main{max-width:950px;padding:24px;margin:auto}nav{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between}a{color:#a7c5ff}a.button{display:inline-block;text-decoration:none;background:#27344e;border:1px solid #465b7b;border-radius:8px;padding:9px 14px}h1{font-size:clamp(24px,4vw,36px)}h2{font-size:20px}section{border:1px solid #30394c;background:#1a202c;border-radius:13px;padding:18px;margin:14px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.warning{border-left:4px solid #f1c47b;background:#24242b}.metrics{display:flex;gap:12px;flex-wrap:wrap}.metric{background:#1a202c;border:1px solid #30394c;border-radius:8px;padding:13px;flex:1;min-width:120px}.metric b{font-size:24px;display:block}li{margin:7px 0}.ref{display:inline-block;padding:4px 8px;background:#27344e;border-radius:5px;margin:3px;white-space:nowrap}article{padding:10px 0;border-bottom:1px solid #30394c}article:last-child{border:0}@media(max-width:600px){main{padding:14px}section{padding:14px}}</style><body><main>"""
 page+=f'<nav><a class=button href="{back}">← К исходной карточке</a><a class=button href="{export}">JSON для локального анализа</a></nav><h1>Пакет событий</h1><p class=meta>Ручная подборка · снимок ревизий · без моделей и автопубликации</p><div class=metrics><div class=metric><b>{packet["event_count"]}</b>карточки</div><div class=metric><b>{packet["unique_reference_count"]}</b>уникальных ссылок</div></div>'
 page+='<section class=warning><h2>Проверка обязательна</h2><ul>'+''.join('<li>'+E(x)+'</li>' for x in packet['limitations'])+'</ul></section>'
 timeline=packet.get('source_chronology',{});dated=timeline.get('dated',[]);undated=timeline.get('undated',[])
 page+=f'<section id=chronology><h2>Хронология источников · {timeline.get("dated_count",0)}</h2><p class=meta>Даты публикаций, активности и ответов, а не время игровых событий. Даты без времени не определяют порядок внутри дня. UTC для точных отметок.</p>'
 if timeline.get('truncated'):page+='<p>Показана ограниченная подборка отметок.</p>'
 datekind={'thread_last_activity':'Последняя активность темы','search_thread_date':'Дата темы по поиску','search_post_date':'Дата сообщения по поиску','direct_reply_date':'Дата прямого ответа','original_statement_date':'Дата исходного заявления','direct_result_date':'Дата проверяемого итогового поста','official_source_date':'Дата официального материала','official_named_update_date':'Дата обновления из заголовка (не публикация)','secondary_source_date':'Дата вторичного материала','video_publication_date':'Публикация видео','telegram_publication_date':'Публикация Telegram','source_date':'Дата источника'}
 def anchors(item):
  ref=item.get('reference_id');links=f'<a class=ref href="#ref-{ref}">#{ref}</a>' if ref else ''
  links+=''.join(f'<a class=ref href="#video-{i}">Видео {i}</a>' for i in item.get('video_pointer_ids',[]))
  links+=''.join(f'<a class=ref href="#tg-{i}">Telegram {i}</a>' for i in item.get('telegram_pointer_ids',[]))
  return links
 if dated:
  page+='<details'+(' open' if len(dated)<=6 else '')+'><summary>Отметки с датой · '+E(dated[0]['date']['day'])+' — '+E(dated[-1]['date']['day'])+'</summary>'
  current=None
  for item in dated:
   when=item['date'];day=when['day']
   if day!=current:page+=f'<h3>{E(day)}</h3>';current=day
   clock=when['time_utc'] or ('часовой пояс не указан' if when['precision']=='timezone_unknown' else 'время не указано')
   page+=f'<article><small class=meta>{E(clock)} · {E(", ".join(datekind.get(k,k) for k in item["date_kinds"]))}</small><div>{anchors(item)} <span class=meta>{E(", ".join(item["event_ids"]))}</span></div></article>'
  page+='</details>'
 else:page+='<p class=meta>Даты источников пока неизвестны.</p>'
 if undated:
  page+=f'<details><summary>Без даты · {timeline.get("undated_count",0)}</summary><p class=meta>Эти записи не включены в датированный порядок.</p>'
  for item in undated:page+='<article>'+anchors(item)+' <span class=meta>'+E(', '.join(datekind.get(k,k) for k in item['date_kinds']))+' · '+E(', '.join(item['event_ids']))+'</span></article>'
  page+='</details>'
 page+='</section>'
 lookup={'context':'Контекст','followup':'Продолжение','discrepancy':'Расхождение'}
 for card in packet['events']:
  anchor=card['event_id']==packet['anchor_event_id']
  states={'needs_review':'Нужна проверка','reply_available':'Есть ответ','same_post_agreement':'Совпадение полей одного поста','conflict':'Расхождение','official_reference':'Официальная ссылка','secondary_reference':'Вторичный источник'}
  href=E('/editorial-brief?'+urllib.parse.urlencode(dict(id=card['event_id'],revision=card['revision'])))
  relations=[lookup.get(r['relation'],r['relation']) for r in packet['relationships'] if r['other_event_id']==card['event_id']]
  page+=f'<section><p class=meta>{E("Основная карточка" if anchor else ", ".join(relations))} · {E(card["event_id"])} · ревизия {card["revision"]}</p><h2><a href="{href}">{E(card["headline_as_source_label"])}</a></h2><p>{E(states.get(card["verification"],card["verification"]))} · {E(card["server_labels_not_verified"] or "Общее")}</p>'
  page+='<p>Основания: '+''.join(f'<a class=ref href="#ref-{rid}">#{rid}</a>' for rid in card['source_references'])+'</p><ul>'+''.join('<li>'+E(x)+'</li>' for x in card['must_verify'])+'</ul>'
  page+=editorial_original_context_html(card.get('original_statement_context'))
  if card.get('revision_changes',{}).get('transitions'):page+=editorial_revision_changes_html(card['revision_changes'],compact=True)
  if card.get('manual_complaint_observations'):page+='<h3>Ручная проверка жалобы — не независимое подтверждение</h3>'+''.join('<article>'+manual_complaint_observation_html(row)+'</article>' for row in card['manual_complaint_observations'])
  if card.get('manual_auction_observations'):
   page+='<h3>Ручные наблюдения — не независимое подтверждение</h3>'+''.join('<article>'+manual_auction_observation_html(row)+'</article>' for row in card['manual_auction_observations'])
  page+='</section>'
 page+='<section id=video-pointers><h2>Связанные видеофрагменты</h2><p class=meta>Только вручную связанные актуальные фрагменты разрешённых исходников. Таймкод — указатель для просмотра, не доказательство события.</p>'
 if packet.get('video_pointers_truncated'):page+='<p>Показана ограниченная подборка до 25 фрагментов; возможны другие связи.</p>'
 if not packet.get('video_pointers'):page+='<p class=meta>Пока нет актуальных связанных фрагментов.</p>'
 def stamp(seconds):
  n=round(seconds*1000);h,rem=divmod(n,3600000);m,rem=divmod(rem,60000);sec,ms=divmod(rem,1000)
  return (f'{h}:' if h else '')+f'{m:02}:{sec:02}.{ms:03}'
 for vid_index,item in enumerate(packet.get('video_pointers',[]),1):
  url=item['url'];vid=item['id'];provider=item['provider']
  safe=(provider=='youtube' and re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) and url=='https://www.youtube.com/watch?v='+vid) or (provider=='rutube' and re.fullmatch(r'[a-f0-9]{32}',vid) and url=='https://rutube.ru/video/'+vid+'/')
  if not safe:continue
  name=E(item['title_as_source_label']);badge='YouTube' if provider=='youtube' else 'RUTUBE'
  page+=f'<article id=video-{vid_index}><p class=meta>{badge} · фрагмент {item["segment_id"]} · ревизия видео {item["video_revision"]}</p><a target="_blank" rel="noopener noreferrer" href="{E(url)}">{name}</a><p><b>{E(stamp(item["start_seconds"]))} – {E(stamp(item["end_seconds"]))}</b>'+(' · низкая уверенность, проверить' if item['low_confidence'] else '')+'</p>'
  page+='<p class=meta>Связано с: '+', '.join(E(x['event_id'])+' (v'+E(x['revision'])+')' for x in item['events'])+'</p></article>'
 page+='</section>'
 page+='<section id=telegram-references><h2>Связанные публикации Telegram</h2><p class=meta>Ручные ссылки на актуальные публичные публикации, не доказательства. Дата относится к публикации.</p>'
 if packet.get('telegram_pointers_truncated'):page+='<p>Показана ограниченная подборка до 30 публикаций.</p>'
 if not packet.get('telegram_pointers'):page+='<p class=meta>Нет актуальных связанных публикаций.</p>'
 for index,item in enumerate(packet.get('telegram_pointers',[]),1):
  url=item['url']
  if not re.fullmatch(r'https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}',url):continue
  page+=f'<article id=tg-{index}><a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(url)}</a><p class=meta>Публикация: {E(item["publication_date"])} · ревизия {item["message_revision"]}</p><p class=meta>Связано с: '+', '.join(E(x['event_id'])+' (v'+E(x['revision'])+')' for x in item['events'])+'</p></article>'
 page+='</section>'
 page+='<section><h2>Общий перечень ссылок</h2><p class=meta>Одна строка на одинаковый URL; способы получения сохранены отдельно.</p>'
 for ref in packet['references']:
  url=ref['url'];safe=isinstance(url,str) and re.fullmatch(r'https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|arzhub\.top/items/changes/\d{4}-\d{2}-\d{2})',url)
  link=f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(url)}</a>' if safe else 'Ссылка не подтверждена'
  page+=f'<article id=ref-{ref["id"]}><b>#{ref["id"]}</b> · {link}<div class=meta>'+str(len(ref['evidence']))+' записей об основаниях, не независимых подтверждений</div>'
  source_types={'forum_thread':'Тема','forum_candidate':'Поисковая тема','forum_result':'Поисковый итог','forum_reply_reference':'Ссылка на ответ','forum_original_reference':'Первый пост','official_help':'Официальная публикация','arzhub_changes':'Вторичный источник'}
  for ev in ref['evidence']:
   page+='<p class=meta>'+E(source_types.get(ev['provider'],ev['provider']))+' · '+E(ev['event_id'])+' · Дата источника: '+E(ev.get('source_date') or 'неизвестна')
   if ev.get('official_title_date'):page+=' · Дата обновления из заголовка (не публикации): '+E(ev['official_title_date'])
   if ev.get('thread_status'):page+=' · '+E(ev['thread_status'])
   if ev.get('reply_status'):page+=' · '+E(ev['reply_status'])
   page+='</p>'
   direct=ev.get('direct_result')
   if direct:
    page+='<p>Поля итогового поста (проверить полномочия): '+E(direct.get('amount') or 'сумма не определена')+' '+E(direct.get('currency') or 'валюта не определена')+'</p>'
  page+='</article>'
 return page+'</section></main></body></html>'


def manual_video_table(rows,hidden):
 out='<details class="panel"><summary>Ручная очередь TikTok · '+str(len(rows))+' ссылок</summary><p class=muted>Вставьте полную публичную ссылку на игровой ролик. Платформа не опрашивается автоматически. Проверяйте источники вручную; это не подтверждённые новости. Не добавляйте личные данные.</p>'
 out+=f'<form method=post action="/manual-video-add" class=toolbar>{hidden}<input name=url required maxlength=2048 placeholder="https://www.tiktok.com/@…/video/…"><input name=note maxlength=300 placeholder="Короткая заметка по игре"><button>Добавить ссылку</button></form>'
 for ident,handle,url,state,note,updated in rows:
  if not re.fullmatch('[1-9][0-9]{14,21}',ident) or not re.fullmatch(r'[A-Za-z0-9_.]{2,24}',handle) or url!='https://www.tiktok.com/@'+handle+'/video/'+ident:continue
  player='https://www.tiktok.com/player/v1/'+ident+'?autoplay=0&controls=1'
  out+=f'<article><small>@{E(handle)} · ID {E(ident)} · ручной источник</small><p><a target="_blank" rel="noopener noreferrer" href="{E(url)}">Оригинал</a> · <a target="_blank" rel="noopener noreferrer" href="{E(player)}">Официальный плеер</a></p><form method=post action="/manual-video-change">{hidden}<input type=hidden name=id value="{E(ident)}"><select name=state>'
  for value,label in [('new','Новый'),('review','На проверке'),('dismissed','Отложен')]:out+=f'<option value="{value}" {"selected" if state==value else ""}>{label}</option>'
  out+=f'</select> <input name=note maxlength=300 value="{E(note)}"><button>Сохранить</button></form><form method=post action="/manual-video-change">{hidden}<input type=hidden name=id value="{E(ident)}"><button name=state value=remove class=danger>Удалить из очереди</button></form></article>'
 return out+'</details>'


def editorial_newsdesk_html(result):
 labels={'official_story':'Официальное событие','auction':'Аукцион','complaint':'Жалоба / пересмотр','official_update':'Обновление','secondary_change':'Изменение предметов'}
 reasons={'conflicting_official_statements':'Официальные сведения противоречат друг другу · уточняется','current_named_statement':'Есть текущие сведения из объявления','promo_source_history':'Связанные публикации о промокоде; текущая доступность не доказана','historical_or_insufficient_current':'Не хватает текущих сведений','dated_direct_evidence_review_authority':'Датированное свидетельство · проверка полномочий','literal_statement_no_authority':'Утверждение источника · не проверено','closed_reply_needs_automatic_verdict':'Закрытая жалоба · есть ответ, исход уточняется автоматически','complaint_review_required':'Жалоба · нужно сверить противоречивые сведения','closed_case_with_substantive_statement':'Закрытая жалоба · есть конкретное утверждение в ответе','auction_direct_fields_observed':'Итог аукциона · поля совпали в тексте и HTML, требуется проверка автора','auction_opening_terms_observed':'Открытая аукционная тема · указаны условия в первом посте','official_card_effective_date':'Официальная карточка · явно указана дата доступности изменений'}
 facts_labels={'game_amount_mentioned':'Сумма в тексте','penalty_duration_mentioned':'Срок в тексте','rule_reference_mentioned':'Пункт правил','outcome_phrase_mentioned':'Формулировка исхода','auction_stake_mentioned':'Ставка в тексте'}
 page="""<!doctype html><html lang=ru><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Редакционная подборка</title><style>
 *{box-sizing:border-box}body{margin:0;background:#10151f;color:#f0f4fa;font:15px/1.5 system-ui,sans-serif;color-scheme:dark}
 .desk{max-width:1070px;padding:24px clamp(14px,4vw,36px) 60px;margin:auto;overflow-wrap:anywhere}
 .desk :where(h1,h2,h3,p){margin:0}.desk h1{font-size:clamp(24px,4vw,34px);line-height:1.2;letter-spacing:-.03em}
 .desk h2{font-size:18px;margin:26px 0 10px}.desk h3{font-size:17px;line-height:1.35;margin:5px 0}
 .desk a{color:#85e9d4;text-underline-offset:3px}.desk a:hover{color:white}
 .desk :focus-visible{outline:3px solid #56dfc2;outline-offset:3px}
 .desk .tools,.desk form,.desk .byline,.desk .counts{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
 .desk .tools{justify-content:space-between;margin-bottom:22px;font-size:14px}.desk .tools a{text-decoration:none}
 .desk .meta,.desk small{color:#afbed3;font-size:13px}.desk p{margin:5px 0}
 .desk .counts{margin:18px 0;align-items:stretch}.desk .counts>*{display:flex;align-items:center;justify-content:space-between;gap:10px;flex:1 1 180px;border:1px solid #314055;border-radius:12px;padding:10px 14px;background:#1a2331;color:#d9e3f2;text-decoration:none;font-size:14px}
 .desk .counts b{font-size:22px;font-variant-numeric:tabular-nums;color:#56dfc2}.desk .counts a:hover{border-color:#56dfc2}
 .desk .counts span b{color:#ccd7e6}.desk .lane{scroll-margin-top:14px}
 .desk article,.desk details.lane{background:#192230;border:1px solid #2e3b50;border-radius:12px;margin:9px 0;padding:13px 16px}
 .desk .lead{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:5px 18px;align-items:center}
 .desk .lead details{grid-column:1/-1}.desk .lead details[open]{border-top:1px solid #314055;padding-top:8px}
 .desk .tag,.desk .pill{display:inline-block;border-radius:6px;padding:3px 8px;background:#26344a;color:#dbe7fd;font-size:12px;margin:2px 3px 2px 0}
 .desk .pill.current{background:#153b39;color:#86efda}.desk .pill.historical{background:#403323;color:#ffda9d}
 .desk .score{color:#c3d0e3;font-size:13px;font-variant-numeric:tabular-nums}
 .desk .button,.desk button,.desk input{display:inline-block;font:inherit;border:1px solid #41546c;border-radius:8px;padding:9px 12px;color:#eaf1fa;background:#233047;max-width:100%}
 .desk .button,.desk button{font-size:14px;text-decoration:none;cursor:pointer}
 .desk .button:hover,.desk button:hover{border-color:#56dfc2}.desk .lead .button,.desk button{color:#08241f;background:#56dfc2;border-color:#56dfc2;font-weight:650;text-align:center}
 .desk .lead .button:hover,.desk button:hover{background:#94efdd}
 .desk .empty{color:#b4c1d4;border:1px dashed #3b4d65;padding:12px 16px;border-radius:10px;font-size:14px}
 .desk .source{padding:10px 0;border-top:1px solid #32435b;margin-top:8px}
 .desk summary{cursor:pointer;padding:5px 0;color:#dbe6f5}.desk summary::marker{color:#56dfc2}
 .desk .lead summary{color:#9bc9dc;font-size:13px}.desk details.lane>summary{font-size:16px;font-weight:600}
 .desk form{margin:12px 0}.desk input{min-width:0;background:#10151f}
 @media(max-width:620px){.desk .lead{grid-template-columns:minmax(0,1fr)}.desk .lead .button{margin-top:5px}.desk article,.desk details.lane{padding:12px}.desk .counts>*{flex-basis:100%;padding:6px 12px}.desk .counts b{font-size:18px}.desk .tools{margin-bottom:14px}}
 </style></head><body><main class=desk>"""
 page+='<nav class=tools aria-label="Разделы редакции"><a href="/?page=editorial">← Все карточки</a><a href="/editorial-official-tg">Официальные объявления</a></nav><h1>Сегодня в редакции</h1><p class=meta>Интерес не равен подтверждению. Здесь ничего не публикуется автоматически.</p>'
 page+='<div class=counts><a href="#primary">Приоритет проверки <b>'+str(len(result['primary']))+'</b></a><a href="#research">Нужно доисследовать <b>'+str(len(result['research']))+'</b></a><span>Редакционные материалы с датой <b>'+str(int(result['legacy_ready']))+'</b></span></div>'
 for lane,title in (('primary','Приоритет редактора'),('research','Нужна проверка и контекст')):
  page+='<section class=lane id="'+lane+'"><h2>'+title+'</h2>'
  if not result[lane]:page+='<div class=empty>Нет подходящих материалов.</div>'
  for row in result[lane]:
   page+='<article class=lead><div><div class=byline><span class="pill '+('current' if lane=='primary' else 'historical')+'">'+E(labels.get(row['kind'],'История'))+'</span><span class=score>интерес '+str(int(row['interest']))+'/100</span>'
   if row.get('scope'):page+='<span class=meta>Метка сервера: '+E(row['scope'])+'</span>'
   page+='</div><h3>'+E(row['title'])+'</h3><p class=meta>'+E(reasons.get(row['reason'],'Требует проверки'))+'</p></div>'
   href=row['href']
   if href=='/editorial-official-tg#story-proposals' or href.startswith(('/editorial-brief?','/editorial-story?')):
    page+='<a class=button href="'+E(href)+'">Проверить источники</a>'
   if row.get('source_date') or row.get('facts') or row.get('members'):
    page+='<details><summary>Факты и даты</summary>'
    if row.get('source_date'):page+='<p class=meta>Дата свидетельства: '+E(row['source_date'])+'</p>'
    for f in row.get('facts',[]):
     page+='<span class=tag>'+E(facts_labels.get(f['kind'],'Сведение'))+': '+E(f['value'])+'</span>'
    for src in row.get('members',[])[:5]:
     url=src['url']
     if not re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):continue
     page+='<div class=source><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">Первичный пост</a> · <small>'+E(src['published_at'])+' · '+('текущий' if src['status']=='observed_current' else 'исторический')+'</small><br>'+''.join(knowledge_fact_html(f) for f in src['facts'][:10])+'</div>'
    page+='</details>'
   page+='</article>'
  page+='</section>'
 leads=result.get('video_leads',{})
 page+='<details class=lane><summary>Видеоразведка · идеи для проверки</summary><p class=meta>Не подтверждённые новости. Заголовок и ссылки из описания лишь помогают выбрать, что стоит посмотреть. Содержимое ролика не проверялось, автоматического скачивания нет.</p>'
 if not leads.get('items'):page+='<section class=empty>Пока нет подходящих свежих роликов.</section>'
 else:
  page+='<p class=meta>Кандидатов: '+str(int(leads['candidates']))+' · уникальных групп: '+str(int(leads['groups']))+'</p>'
  for x in leads['items'][:12]:
   if not re.fullmatch(r'[A-Za-z0-9_-]{11}',x['id']):continue
   url='https://www.youtube.com/watch?v='+x['id']
   detail='/?'+urllib.parse.urlencode(dict(page='video',q=x['id']))
   page+='<article><span class="pill historical">Непроверенный видеосигнал</span><h3><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">'+E(x['title'])+'</a></h3><p class=meta>'+E(x['channel'])+' · '+E(x['date'])+'</p>'
   for label in x['event_topics']+x['topics']:page+='<span class=tag>'+E(label)+'</span>'
   if x['official']:page+='<span class=tag>Официальный канал</span>'
   for pointer in x['pointers']:
    link=pointer.get('url','');kind=pointer.get('kind','')
    if kind=='forum' and re.fullmatch(r'https://forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/)',link):label='Форум'
    elif kind=='official_tg' and re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',link):label='Официальный Telegram'
    elif kind=='official_help' and re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+',link):label='Официальная карточка'
    else:continue
    page+='<div class=source><a href="'+E(link)+'" target="_blank" rel="noopener noreferrer">'+label+' · ссылка из описания</a></div>'
   page+='<p><a class=button href="'+E(detail)+'">Открыть карточку ролика</a></p></article>'
  page+='<p><a class=button href="/?page=video">Все видеоматериалы</a></p>'
 page+='</details>'
 page+='<details class=lane id=history '+('open' if result.get('history_query') else '')+'><summary>История игровых событий</summary><p class=meta>До 30 дней сохранённых свидетельств. История не заменяет проверку актуального состояния.</p><form method=get action="/editorial-desk#history"><input aria-label="Название события" name=q maxlength=100 placeholder="Название события" value="'+E(result.get('history_query',''))+'"><button>Поиск</button></form>'
 for row in result.get('history',[]):
  page+='<details><summary>'+E(row['title'])+' · '+str(len(row['sources']))+' источников</summary>'
  for src in row['sources']:
   url=src['url']
   if re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):page+='<div class=source><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">Исторический снимок</a> · '+E(src['published_at'])+'<br>'+''.join(knowledge_fact_html(f) for f in src['facts'][:12])+'</div>'
  page+='</details>'
 if not result.get('history'):page+='<p class=meta>История пока не найдена.</p>'
 if result.get('official_history'):
  page+='<details class=lane '+('open' if result.get('history_query') else '')+'><summary>Архив официальных изменений · '+str(len(result['official_history']))+'</summary><p class=meta>Справочный материал, не свежие новости. Дата публикации не установлена.</p>'
  official_subjects={'sim_auction':'SIM-аукцион','item_market':'Item Market','interserver':'Межсерверные перелёты','anticheat':'Античит','battle_pass':'Боевой пропуск','mining':'Майнинг','auction':'Аукционы','family':'Семьи','transport':'Транспорт','inventory':'Предметы','market':'Рынок','performance':'Производительность','premium':'Премиум','bonus':'Бонусы','quest':'Задания','snow':'Снег','skin':'Скины','bundle':'Наборы','penalty':'Наказания'}
  for row in result['official_history']:
   url=row['url']
   if not re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+',url):continue
   page+='<article><h3><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">'+E(row['title'])+'</a></h3><p class=meta>Выделено фрагментов: '+str(int(row['claim_count']))+'</p>'
   if row['effective_date']:page+='<p class=meta>Указанная дата доступности: '+E(row['effective_date'])+'</p>'
   elif row['title_date']:page+='<p class=meta>Дата только в заголовке: '+E(row['title_date'])+'</p>'
   page+='<p>'+E(', '.join(official_subjects.get(x,x) for x in row['subjects']))+'</p>'
   for claim in row['matching_claims']:
    for n in claim['numerics']:page+='<span class=tag>'+('до ' if n['qualifier']=='upper_bound_mentioned' else '')+E(str(n['value']))+' '+E(n['unit'])+'</span>'
   page+='</article>'
  page+='</details>'

 page+='</details><details class=lane><summary>Почему остальной поток не показан</summary>'
 names={'no_direct_evidence':'Нет прямого свидетельства','basis_missing_or_invalid':'Неясное основание','official_title_date_only':'Дата только в заголовке','outside_window':'Старые','conflict':'Расхождения','secondary_only':'Вторичный источник','dirty':'На перепроверке','scope_unconfirmed':'Сервер не подтверждён','stale_or_other':'Устаревшие'}
 for k,v in sorted(result['legacy_gate_reasons'].items(),key=lambda x:-x[1]):page+='<p>'+E(names.get(k,k))+': '+str(int(v))+'</p>'
 return page+'</details></main></body></html>'



def editorial_story_packet_html(packet):
 import datetime
 reasons={'promo_validity_not_established':'Срок и возможность активации не подтверждены','promo_release_not_established':'Нет связанного объявления о выдаче кода','no_current_evidence':'Нет актуального свидетельства','no_explicit_event_rule_or_date':'Не найдено явно сформулированное правило, дата начала или награда','resolve_conflicting_statements':'Требуется разрешить расхождения','independent_confirmation_not_established':'Независимого подтверждения нет'}
 labels={'multiple_promo_codes':'Разные коды в ответах на одно объявление','same_condition_different_multiplier':'При одинаковых условиях указаны разные множители','multiple_explicit_start_dates':'Указаны разные даты начала с явным годом','multiple_explicit_end_dates':'Указаны разные даты окончания','end_precedes_start':'Дата окончания раньше даты начала'}
 refs={f['ref']:f for f in packet['claims']}
 page="""<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>ARZ Pulse · Материалы события</title><style>
 *{box-sizing:border-box}body{background:#10131a;color:#e8edf7;margin:0;font:15px system-ui;line-height:1.55}main{max-width:1000px;margin:auto;padding:28px}a{color:#a7c5ff}h1{font-size:clamp(25px,4vw,36px)}article,section{border:1px solid #30394c;border-radius:12px;background:#1a202c;padding:16px;margin:12px 0;overflow-wrap:anywhere}.meta{color:#a1aec4;font-size:13px}.legacy{color:#ffdaa0}.current{color:#9ae0c5}.warn{border-color:#785c36} code{font-size:12px;color:#b7c4db}@media(max-width:600px){main{padding:14px}}</style><body><main>"""
 page+='<a href="/editorial-desk">← Редакционная подборка</a><h1>'+E(packet['title'])+'</h1><p class=meta>Хронология публикаций, не автоматически восстановленное состояние игры. Не готово к публикации.</p>'
 page+='<section class=warn><h2>Что нужно проверить</h2><ul>'+''.join('<li>'+E(reasons.get(x,x))+'</li>' for x in packet['missing'])+'</ul>'
 for conflict in packet['conflicts']:
  page+='<p>'+E(labels.get(conflict['kind'],conflict['kind']))+': '+', '.join('<a href="#f-'+E(r)+'">'+E(r[:8])+'</a>' for r in conflict['refs'])+'</p>'
 page+='</section>'
 promo=packet.get('promo')
 if promo:
  stages={'pending':'Обещание; выдача пока не установлена','reported_issued':'Источник объявил выдачу промокода','conflict':'Несогласованные коды в объявлениях','unresolved':'Не хватает связанного исходного обещания'}
  page+='<section><h2>История промокода</h2><p>'+E(stages.get(promo['stage'],'Требуется проверка'))+'</p><p class=meta>Связь по штатным ответам канала, а не похожим словам. Даже объявленный ранее код может уже не работать.</p></section>'
 plan=packet.get('local_plan')
 if plan:
  angles={'event_launch':'Начало события','event_end':'Окончание события','event_rules':'Правила события','announced_reward':'Объявленная награда'}
  page+='<section><h2>Черновая редакционная структура</h2><p>'+E(angles.get(plan['angle'],plan['angle']))+' · локальный отбор, не готовый сценарий</p><ol>'+''.join('<li><a href="#f-'+E(r)+'">'+E(r[:8])+'</a> '+knowledge_fact_html(refs[r])+'</li>' for r in plan['refs'])+'</ol></section>'
 page+='<h2>Хронология источников</h2>'
 for src in packet['timeline']:
  stamp=datetime.datetime.fromtimestamp(src['source_date'],datetime.timezone.utc).isoformat()
  label='Текущий снимок' if src['status']=='observed_current' else 'Исторический снимок'
  page+='<article><a href="'+E(src['source_url'])+'" target="_blank" rel="noopener noreferrer">Первичный пост</a> · <span class="'+('current' if src['status']=='observed_current' else 'legacy')+'">'+label+'</span><p class=meta>'+E(stamp)+'</p>'
  parent=src.get('native_reply_to')
  if isinstance(parent,str) and re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',parent):page+='<p class=meta>Штатный ответ на <a target="_blank" rel="noopener noreferrer" href="'+E(parent)+'">предыдущую публикацию</a></p>'
  for ref in src['refs']:
   f=refs[ref];page+='<div id="f-'+E(ref)+'">'+knowledge_fact_html(f)+' <code>'+E(ref[:8])+'</code></div>'
  page+='</article>'
 refs_context=packet.get('official_reference_context',{})
 if refs_context.get('articles'):
  page+='<h2>Прямые ссылки на официальные статьи</h2><p class=meta>Один первоисточник, не независимое подтверждение. Неизвестные статьи не загружаются автоматически.</p>'
  for row in refs_context['articles']:
   url=row['target_url']
   if not re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+',url):continue
   card=row['card'];page+='<article><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">'+E(card['title'] if card else 'Неиндексированная статья')+'</a>'
   if card:page+='<p class=meta>'+('Архивный контекст' if card['historical_context_only'] else 'Явная дата доступности за неделю')+' · '+E(card['effective_date'] or 'дата доступности не указана')+' · '+str(int(card['claim_count']))+' фрагментов</p>'
   page+='<p><a href="#f-'+E(row['ref'])+'">Ссылка в первичном посте</a></p></article>'
 if refs_context.get('corrections'):
  page+='<h2>Указанные исправления и уточнения</h2><p class=meta>Ссылка отмечает заявленное исправление, но не разрешает противоречие автоматически.</p>'
  labels={'not_in_current_story':'Предыдущий пост не входит в текущую историю','chronology_mismatch':'Хронология не подтверждает ссылку на предыдущее','prior_legacy_snapshot':'Предыдущий снимок не перепроверен','prior_current_snapshot':'Прямо указан предыдущий текущий снимок'}
  for row in refs_context['corrections']:
   url=row['target_url']
   if not re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):continue
   page+='<article><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">Предыдущий пост</a> · '+E(labels.get(row['status'],'Требуется проверка'))+'<p><a href="#f-'+E(row['ref'])+'">Указанное исправление</a></p></article>'
 if packet.get('video_pointers'):
  page+='<h2>Видео с прямой ссылкой на объявление</h2><p class=meta>Ссылка в описании YouTube, не проверенное содержание ролика.</p>'
  for row in packet['video_pointers']:
   url=row['url']
   if re.fullmatch(r'https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}',url):
    page+='<article><a href="'+E(url)+'" target="_blank" rel="noopener noreferrer">'+E(row['title_as_source_label'])+'</a><p class=meta>'+E(row['publication_date'])+'</p></article>'
 return page+'</main></body></html>'


def editorial_case_v1_preview_html(packet,current_tokens):
 # Local synthetic route only, verified by app before this lazy import.
 from cases.brief.render import case_card_html
 return case_card_html(packet,current_tokens)

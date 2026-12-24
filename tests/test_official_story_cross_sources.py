"""Exact first-party links are context, not independent verification."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 article='https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture';unknown='https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/234567-unknown';prior='https://t.me/arizona_rpcom/11'
 assert not any(k in ('official_article_reference','official_correction_reference') for k,*_ in m.knowledge_official_extract('https://bad.test/?url='+article+' Исправление к посту '+prior+'?private=x'))
 old=datetime.datetime.fromtimestamp(now-20*86400,datetime.timezone.utc).strftime('%d.%m.%Y')
 html=f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>Обновление</h3><p>Изменения доступны на всех серверах с {old}. 1. Исправлена работа Item Market.</p></a>'
 entries,ev=m.external_parse_help_listing(html.encode(),now);assert m.external_save('official.patchnotes',entries,{},now,help_evidence=ev)
 with m.db() as c:
  item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
  for mid,body in ((11,'Зимняя лихорадка. x3 для аккаунтов старше недели.'),(12,'Зимняя лихорадка. Исправление к посту '+prior+'\nx4 для аккаунтов старше недели. '+article+' '+unknown)):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,now-200+mid,body));c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,mid))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now);sid=m.knowledge_story_desk(c,now)[0]['story_id']
  packet=m.editorial_story_packet(c,sid,now);ctx=packet['official_reference_context']
  assert len(ctx['articles'])==2 and len(ctx['corrections'])==1,ctx
  assert ctx['articles'][0]['card']['historical_context_only'] and ctx['articles'][1]['card'] is None,ctx
  assert ctx['corrections'][0]['status']=='prior_current_snapshot' and not ctx['corrections'][0]['correction_resolved']
  assert packet['conflicts'] and not packet['model_eligible'] and packet['independent_origins']==1
  from panel_ui import editorial_story_packet_html
  assert 'Указанные исправления' in editorial_story_packet_html(packet)
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
  packet=m.editorial_story_packet(c,sid,now);assert all(x['card'] is None for x in packet['official_reference_context']['articles'])
  c.execute("UPDATE messages SET text='Зимняя лихорадка. x4 для аккаунтов старше недели.' WHERE chat=? AND id=12",(peer,));c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=12",(peer,));m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  packet=m.editorial_story_packet(c,sid,now);assert packet['official_reference_context']==dict(articles=[],corrections=[])
 print('Official linked context PASS: exact same-origin article archive, unknown target, reported correction link not resolution, disabled/stale edit withdrawal; $0')

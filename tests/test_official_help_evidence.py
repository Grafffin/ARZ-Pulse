import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());day=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).strftime('%d.%m.%Y')
 updated=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime('%b %d, %Y')
 def page(amount=10,only_title=False,actual=True):
  title=f'Исправления и улучшения от {day}'
  a=f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>{title}</h3>'
  if not only_title:a+=f'<div>PRIVATE_FIXTURE_BODY. Список изменений, которые доступны на всех серверах с {day}.</div><p>1. Повышен лимит суммы на аукционе SIM-карт до {amount} млрд VC$; 2. Исправлена работа Item Market.</p><small>Обновлено {updated}</small>'
  a+='</a>'
  a+='<a href="/hc/arizona-rp/articles/234567-old"><h3>Обновление от 01.01.2025</h3><p>Добавлен новый автомобиль. Обновлено '+updated+'</p></a>'
  return a.encode()
 entries,evidence=m.external_parse_help_listing(page(),now)
 assert len(entries)==2 and evidence['123456']['shape']=='structured',evidence
 a=evidence['123456'];assert a['effective_date']==datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).date().isoformat()
 assert any(n['value']==10000000000 and n['unit']=='VC$' for f in a['claims'] for n in f['numerics']),a
 assert 'PRIVATE_FIXTURE_BODY' not in repr(evidence)
 assert evidence['234567']['effective_date']==''
 assert m.external_parse_help(page())==entries
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
 assert m.external_save('official.patchnotes',entries,{},now,help_evidence=evidence)
 m.editorial_reconcile(now)
 with m.db() as c:
  packet=m.official_help_packet(c,'official:123456',now);assert packet and packet['recent_explicit_effective'] and packet['publication_date'] is None
  assert not m.official_help_packet(c,'official:234567',now)['recent_explicit_effective']
  feed=m.editorial_newsdesk_read(c,now);assert any(x['reason']=='official_card_effective_date' for x in feed['primary']),feed
  assert not any('234567' in x['href'] for x in feed['primary'])
  initial=c.execute("SELECT revision FROM external_entries WHERE provider='official_help' AND remote_id='123456'").fetchone()[0]
  rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='official:123456'").fetchone()[0]
 from cases.brief.observed import read_event_card,validate_selection
 with m.db() as c:
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  card=read_event_card(m,c,'official:123456',rev,now)
  from quality.sample_plan import export
  sample=export(c,now=now,limit=60)
  from quality.sample_plan_v2 import export as export_v2
  v2=export_v2(c,now=now,limit=60)
  assert v2['pool_by_kind']['official_update']['pool_examined']>=1
  assert any(x['kind']=='official_update' and x['observations'] for x in v2['items'])

  assert sample['selected']<=60
  item=next(x for x in sample['items'] if x['kind']=='official_update' and any('123456' in r['url'] for r in x['links']))
  assert any(z['kind']=='official_change_statement' for o in item['observations'] for z in o['facts']),item
  assert not item['publication_ready'] and not item['authority_verified']
  assert 'Example_Player' not in repr(sample) and 'PRIVATE_NAME_FIXTURE' not in repr(sample) and 'PRIVATE_FIXTURE_BODY' not in repr(sample)

  assert card and card['kind']=='official_update' and all(x['date_kind']=='explicit_effective_date' for x in card['facts']),card
  assert any('до 10 000 000 000 VC$' in x['attributed_text'] for x in card['facts'])
  assert 'publication_date_unknown' in card['missing'] and not card['publication_ready']
  assert validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
  assert not validate_selection(card,dict(refs=[card['facts'][0]['ref']],missing=card['missing']))
 import threading,urllib.request,base64,os
 from unittest.mock import patch
 from urllib.parse import urlencode
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
 try:
  with patch.dict(os.environ,{'ARZPULSE_EDITORIAL_WORKSPACE':'local-db-fixture-v1'}):
   url=f'http://127.0.0.1:{server.server_port}/editorial-workspace-v1'
   auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
   q='?'+urlencode(dict(id='official:123456',revision=rev,kind='official_update',lane='all'))
   def get(q):
    with urllib.request.urlopen(urllib.request.Request(url+q,headers={'Authorization':auth})) as res:return res.read().decode()
   data=json.loads(get(q+'&format=json'));assert data['card']['kind']=='official_update',data
   d0=data['draft'];assert data['draft_error'] is None and d0['state']=='research_summary',data
   assert any('до 10 000 000 000 VC$' in s['text'] and s['modality']=='mentioned_upper_bound_not_assigned' for s in d0['sentences']),d0
   assert any(s['modality']=='reported_effective_date_not_publication' for s in d0['sentences'])
   assert 'publication_date_unknown' in d0['missing'] and not d0['publication_ready']
   assert data['plan_error'] is None and {'verify_original_article','verify_patch_implementation'}<={t['operation'] for t in data['research_plan']['tasks']}
   from cases.brief.dependencies import digest
   assert data['card']['digest']==digest({k:v for k,v in data['card'].items() if k!='digest'})
   assert 'publication_date_unknown' in next(x for x in data['readiness']['rules'] if x['rule']=='F05')['missing']
   assert next(x for x in data['readiness']['rules'] if x['rule']=='F11')['state']=='observed_partial'
   assert not data['card']['patch_fix_review']['implementation_verified']
   h=get(q);assert '10 000 000 000 VC$' in h and 'Изменения обновления' in h and 'Дата публикации неизвестна' in h and 'publication_date_unknown' not in h
   from editorial_ui.review import ReviewJournal
   review_key='official:123456';review_revision=rev;review_token=data['dependencies']['projection_token']
   assert 'Сохранить заметку' in h
   def review_post(action,text,seq,expected=review_token,revision=review_revision,status=200,**extra):
    body=urlencode(dict(csrf=m.CSRF,id=review_key,revision=revision,projection=expected,seq=seq,action=action,text=text,kind='official_update',lane='all',entry='radar',**extra)).encode()
    try:
     with urllib.request.urlopen(urllib.request.Request(url.replace('-v1','-review'),data=body,headers={'Authorization':auth})) as response:
      assert response.status==status and 'entry=radar' in response.url
      return response.read().decode()
    except urllib.error.HTTPError as error:
     assert error.code==status,(error.code,error.read())
   assert 'fixture note multigenre' in review_post('note','fixture note multigenre',0)
   journal=ReviewJournal(m.DATA/'workspace-review-fixture.db',initialize=False)
   rows=journal.actions(review_key);assert len(rows)==1 and rows[0]['action']=='note' and rows[0]['projection']==review_token
   review_post('note','fixture stale note',rows[-1]['seq'],expected='1'*64,status=409)
   rows=journal.actions(review_key);assert len(rows)==2 and rows[-1]['action']=='stale_draft'
   review_post('undo','fixture undo',rows[-1]['seq'],action_seq=rows[0]['seq'])
   assert journal.actions(review_key)[-1]['action']=='undo'

 finally:server.shutdown();server.server_close();t.join()
 brief=m.editorial_brief('official:123456',rev)
 outline=brief['local_editorial_outline'];assert outline['state']=='draft_for_review' and not outline['publication_ready'],outline
 assert any('до 10 000 000 000 VC$' in f['attributed_text'] for f in outline['facts'])
 assert all('PRIVATE_FIXTURE_BODY' not in f['attributed_text'] for f in outline['facts'])
 assert not m.editorial_source_draft(dict(brief,official_help_packet=dict(brief['official_help_packet'],recent_explicit_effective=False)),now)

 from panel_ui import editorial_brief_html
 assert 'Изменения из официальной карточки обновления' in editorial_brief_html(brief)
 entries,ev=m.external_parse_help_listing(page(11),now+5)
 m.external_save('official.patchnotes',entries,{},now+5,help_evidence=ev);m.editorial_reconcile(now+5)
 with m.db() as c:
  packet=m.official_help_packet(c,'official:123456',now+5)
  assert packet['source_revision']==initial+1 and any(n['value']==11000000000 for f in packet['claims'] for n in f['numerics'])
  assert c.execute("SELECT count(*) FROM official_help_evidence WHERE article_id='123456'").fetchone()[0]==2
  assert m.official_help_history_read(c,'Item Market',now+5)
  assert not m.official_help_history_read(c,'несуществующий_термин',now+5)
  assert all(x['historical_context_only'] and not x['publication_ready'] for x in m.official_help_history_read(c,'',now+5))
 # A separate public case mentions the same precise game mechanic, not a person.
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 root='https://forum.arizona-rp.com/threads/303/'
 assert m.external_save('forum.3630',[('303','fixture complaint',root,datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(),'Drake · Жалоба: заявление, не доказанный факт · Закрыта')],{},now+5)
 with m.db() as c:
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status) VALUES('303','forum.3630','forum_thread',1,'fixture','done',?,?, '31','32','Закрыта')",(now,now))
  body='Жалоба на работу Item Market.'
  m.knowledge_forum_ingest(c,'forum_thread','303','31',1,'original_statement',dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-10),now)
  links=m.forum_official_mechanic_context(c,'forum:303',now+5)
  assert links and links[0]['mechanic']=='item_market' and not links[0]['causation_proven'] and not links[0]['publication_ready'],links
  assert all(x['mechanic']!='sim_auction' for x in links)
  # Disable source: nothing stale is offered as contextual evidence.

  c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
  assert not m.official_help_packet(c,'official:123456',now+5)
  assert not m.forum_official_mechanic_context(c,'forum:303',now+5)
 print('Official listing PASS: existing HTML poll only, strict date semantics, 10bn VC$ upper-bound, changed body new revision, old article not fresh, no raw text, source disabled guard; $0')

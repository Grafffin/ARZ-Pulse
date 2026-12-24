"""Paraphrased official public archive acceptance and adversarial controls.
Source IDs 1603,1605,1606,1611,1616,1622; relative time replay only.
Provider reply header is simulated, not an assertion of live VPS metadata.
"""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 def insert(c,mid,body,parent=None,cross=None,observe=True):
  ts=now-2000+mid
  c.execute('INSERT INTO messages VALUES(?,?,?,?,0)',(peer,mid,ts,body));c.execute('INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)',(peer,mid))
  obj=types.SimpleNamespace(id=mid,raw_text=body,date=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc),edit_date=None,reply_to=types.SimpleNamespace(reply_to_msg_id=parent,reply_to_peer_id=cross) if parent else None)
  if observe:m.official_reply_observe(c,peer,obj)
  return obj
 def sync(c):m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
 def promo(c):
  stories=[x for x in m.knowledge_story_desk(c,now) if x['relation']=='native_promo_replies_proposed'];assert len(stories)==1,stories
  return stories[0],m.editorial_story_packet(c,stories[0]['story_id'],now)
 def ids(story):return [int(x['url'].rsplit('/',1)[-1]) for x in story['members']]
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
  insert(c,1603,'Промо за 6 уровень канала. После достижения обещаны игровые награды.')
  insert(c,1605,'Вы всё ещё хотите промик?',1603)
  sync(c);story,packet=promo(c);assert ids(story)==[1603,1605] and packet['promo']['stage']=='pending' and not packet['model_eligible'];sid=story['story_id'];token=packet['review_token']
  body='Взяли 6 уровень, спасибо за бусты.\nДержите промик: BOOSTARZ'
  # The real archive's first clause and issue marker are one sentence. This
  # artificial split is not sufficient for an automatic issuance statement.
  assert not any(k=='promo_code_issued' for k,*_ in m.knowledge_official_extract(body))
  body='Взяли 6 уровень, спасибо за бусты 🤩 Держите промик: BOOSTARZ'
  release=insert(c,1606,body,1603)
  # Unrelated promo link and cross-channel native reply cannot join.
  insert(c,1607,'Хотите промокод? https://t.me/arizona_rpcom/1603')
  insert(c,1608,'Взяли 6 уровень, спасибо за бусты. Держите промик: OTHER',1603,cross=-1004567891111)
  insert(c,1609,'Взяли 7 уровень, спасибо за бусты 🤩 Держите промик: OTHER',1603)
  insert(c,1611,'В следующем обновлении появится возможность продавать икру. Скоро.')
  insert(c,1616,'Новогодний розыгрыш с 17 декабря до 14 января. Главные призы для 100 победителей.')
  insert(c,1622,'Зимняя лихорадка. x3 для аккаунтов старше недели. Участвуйте также: https://t.me/arizona_rpcom/1616')
  sync(c);story,packet=promo(c);assert ids(story)==[1603,1605,1606],story
  assert story['story_id']==sid and packet['review_token']!=token and packet['promo']['stage']=='reported_issued' and packet['promo']['validity']=='unknown' and not packet['model_eligible'] and not packet['publication_ready']
  assert [x.get('native_reply_to') for x in packet['timeline']]==[None,'https://t.me/arizona_rpcom/1603','https://t.me/arizona_rpcom/1603']
  assert len(packet['promo']['release_refs'])==1 and [x['value'] for x in packet['claims'] if x['kind']=='promo_code_issued']==['BOOSTARZ']
  from cases.brief.observed import read_story_card,validate_selection
  if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:m.external_yt_attach(c)
  c.execute('PRAGMA query_only=ON')
  card=read_story_card(m,c,sid,packet['review_token'],now)
  assert card and 'promo_validity_not_established' in card['missing'],card
  assert any('BOOSTARZ' in x['attributed_text'] and 'не подтверждена' in x['attributed_text'] for x in card['facts']),card
  assert validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
  c.execute('PRAGMA query_only=OFF')
  from panel_ui import editorial_story_packet_html
  html=editorial_story_packet_html(packet);assert 'История промокода' in html and 'BOOSTARZ' in html and 'может уже не работать' in html
  groups={x['title']:ids(x) for x in m.knowledge_story_desk(c,now)};assert groups['Новогодний розыгрыш']==[1616] and groups['Зимняя лихорадка']==[1622],groups
  # Same visible text and same revision, conflicting metadata: remove edge,
  # invalidate review immediately, do not accept later duplicate as proof.
  release.reply_to.reply_to_msg_id=1605;assert not m.official_reply_observe(c,peer,release)
  assert m.editorial_story_packet(c,sid,now) is None
  release.reply_to.reply_to_msg_id=1603;assert not m.official_reply_observe(c,peer,release)
  sync(c);story,packet=promo(c);assert ids(story)==[1603,1605] and packet['promo']['stage']=='pending'
  # Re-observation of a new edited revision may establish a new exact edge.
  new=body+'!';c.execute('UPDATE messages SET text=? WHERE chat=? AND id=?',(new,peer,1606));c.execute('UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=?',(now,peer,1606));release.raw_text=new;release.edit_date=datetime.datetime.fromtimestamp(now,datetime.timezone.utc)
  assert m.official_reply_observe(c,peer,release);sync(c);story,packet=promo(c);assert packet['promo']['stage']=='reported_issued'
  c.execute('UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=?',(peer,1606));assert m.editorial_story_packet(c,sid,now) is None
  sync(c);story,packet=promo(c);assert packet['promo']['stage']=='pending'
  # Existing budget unchanged and no second round after 6h reservation.
  insert(c,1630,'Хотите промокод?',1603,observe=False)
 with m.db() as c:pass
 assert m.official_model_recheck_reserve(peer,now)==[1630]
 assert m.official_model_recheck_reserve(peer,now)==[]
 print('Official promo series PASS: pending→issued, exact native reply anchor, unrelated CTA/fishing/giveaway isolated, conflicting revision and deletion retract, unchanged six-hour budget; $0')

import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());article='https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture';tg='https://t.me/arizona_rpcom/123'
 txt=f'Новости {article}. {tg} https://t.me/s/arizona_rpcom/123 https://t.me/other/123 https://t.me/arizona_rpcom/456?x=y https://bad.example/?url={article} https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture#private'
 refs=m.official_direct_reference(txt)
 assert refs==[('official_help',article),('official_tg',tg)],refs
 with m.db() as c:
  sid=c.execute("SELECT id FROM external_sources WHERE provider='youtube' LIMIT 1").fetchone()[0]
  c.execute("UPDATE external_sources SET enabled=1 WHERE id IN (?, 'official.patchnotes')",(sid,))
 assert m.external_save('official.patchnotes',[('123456','Обновление',article)],{},now)
 m.editorial_reconcile(now)
 vid='AbCdEf12345';url='https://www.youtube.com/watch?v='+vid;date=datetime.datetime.fromtimestamp(now-120,datetime.timezone.utc).isoformat()
 assert m.external_yt_save(sid,[(vid,'Новости Arizona RP',url,date,'Аризона')],[vid],now,{vid:dict(forum={('111','42')},official=refs)})
 with m.db() as c:
  out=m.youtube_official_pointer_rows(c,[article,tg,'https://t.me/other/123'],now)
  assert len(out)==1 and set(out[0]['targets'])=={article,tg} and not out[0]['content_verified'],out
  er=c.execute("SELECT revision FROM editorial_events WHERE event_id='official:123456'").fetchone()[0]
  brief=m.editorial_brief_read(c,'official:123456',er)
  pointers=m.editorial_video_exact_references(c,brief,now);assert len(pointers)==1 and pointers[0]['targets']==[article],pointers
  assert c.execute("SELECT count(*) FROM yt.youtube_forum_citations").fetchone()[0]==1
  # Official Telegram pointer is displayed only for a current verified story member.
  peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
  entry=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(entry['id'],'tg',json.dumps(entry)))
  assert m.official_tg_observe(c,h,peer,peer,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,123,now-100,'Зимняя лихорадка стартует 23 декабря 2026.'))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,123))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  story=m.knowledge_story_desk(c,now)[0]
  packet=m.editorial_story_packet(c,story['story_id'],now);assert len(packet['video_pointers'])==1 and packet['video_pointers'][0]['targets']==[tg]
  c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=123",(peer,))
  assert not m.editorial_story_packet(c,story['story_id'],now)

  c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(sid,))
  assert m.youtube_official_pointer_rows(c,[article],now)==[]
  c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  c.execute("UPDATE yt.external_entries SET revision=2 WHERE remote_id=?",(vid,))
  assert m.youtube_official_pointer_rows(c,[article],now)==[]
 # Poll same video afresh, description edited: old official references removed.
 assert m.external_yt_save(sid,[(vid,'Новости Arizona RP',url,date,'Аризона')],[vid],now+1,{vid:dict(forum=set(),official=[])})
 with m.db() as c:assert m.youtube_official_pointer_rows(c,[article,tg],now+1)==[]
 # Removed video clears all rows.
 assert m.external_yt_save(sid,[],[vid],now+2,{})
 with m.db() as c:
  m.external_yt_attach(c) if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')} else None
  assert c.execute('SELECT count(*) FROM yt.youtube_official_citations').fetchone()[0]==0
 print('Official video pointers PASS: exact links, no redirect/query/fragment/private, current YouTube revision and enablement, forum compatibility, edit/delete removal, metadata only; $0')

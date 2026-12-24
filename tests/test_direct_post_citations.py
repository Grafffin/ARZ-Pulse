import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True;m.heavy_ok=lambda:True
 for fname in ('forum-api.key','youtube-api.key'):
  key=m.DATA/fname;key.write_text('a'*32);key.chmod(0o600)
 m.external_forum_enable(True);m.external_yt_enable(True);now=int(time.time())
 root='https://forum.arizona-rp.com/';post=root+'posts/700/'
 assert m.editorial_forum_references(post)=={(None,'700')}
 assert m.editorial_forum_references(post+'#post-700')=={(None,'700')}
 for bad in (post+'#post-701',post+'?x=1',root+'posts/0700/',root+'posts/700/other','https://evil.test/?url='+post,root+'posts/700/#anything'):
  assert not m.editorial_forum_references(bad),bad
 clipped=' '*(16000-len(post)+1)+post+'9'
 assert not m.editorial_forum_references(clipped)
 assert m.editorial_forum_match_known(post,'forum:111',{'700'})==[{'thread_id':'111','post_id':'700','kind':'same_known_post','independent_confirmation':False}]
 assert m.editorial_forum_match_known(post,'forum:111',{'701'})==[]
 assert m.editorial_forum_match_known(post+' '+root+'threads/111/post-700','forum:111',{'700'})==m.editorial_forum_match_known(post,'forum:111',{'700'})
 m.external_save('forum.3767',[('111','Фиктивная тема',root+'threads/111/','2026-12-23','Drake · Аукционная тема · Открыта'),('222','Другая тема',root+'threads/222/','2026-12-23','Drake · Аукционная тема · Открыта')],{},now)
 m.external_save('forum.results',[('700','Фиктивная тема',root+'threads/111/post-700','2026-12-23','Drake · Аукцион завершён')],{},now);m.editorial_reconcile(now)
 p=-1001234567890;handle='public_channel'
 item=dict(id='tg:'+handle,platform='tg',handle=handle,url='https://t.me/'+handle,status='active_verified',ingest_mode='public_posts_only')
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(handle,p,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(p,handle))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  c.executemany("INSERT INTO messages VALUES(?,?,?,?,0)",[(p,1,now,post),(p,2,now,root+'posts/701/'),(p,3,now,clipped)])
 assert [x['url'] for x in m.editorial_tg_references('forum:111',1,now)['candidates']]==['https://t.me/public_channel/1']
 assert not m.editorial_tg_references('forum:222',1,now)['candidates']
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel;ids=['Abcdef12345','Bbcdef12345','Cbcdef12345']
 entries=[(v,'Фиктивное видео','https://www.youtube.com/watch?v='+v,'2026-12-23T12:00:00Z','Проверить игру') for v in ids]
 m.external_yt_save(sid,entries,ids,now,{ids[0]:{(None,'700')},ids[1]:{(None,'701')},ids[2]:{('111','700'),(None,'700')}})
 with m.external_yt_db() as c:assert c.execute("SELECT thread_id,post_id FROM youtube_forum_citations WHERE video_id=?",(ids[0],)).fetchone()==('','700')
 exact=m.editorial_context_video('forum:111',1,now)['exact_references']
 assert {x['id'] for x in exact}=={ids[0],ids[2]} and all(x['known_post_ids']==['700'] for x in exact)
 assert not m.editorial_context_video('forum:222',1,now)['exact_references']
 # Change public metadata or delete source link; old post-only association disappears.
 m.external_yt_save(sid,entries,ids,now+1,{k:set() for k in ids})
 assert not m.editorial_context_video('forum:111',1,now+1)['exact_references']
 print('PASS canonical posts/ID only current known event post, no wrong-thread guesses, aliases dedup, truncation boundary, Telegram/YouTube and refresh removal')

import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);now=int(time.time())
 wave=list(m.EXT_YT_WAVE8_CHANNELS);old=[x for x in m.EXT_YT_CHANNELS if x not in wave];paused='youtube.'+old[0]
 assert len(old)==68 and len(wave)==2 and all(m.EXT_YT_INTERVALS[x]==21600 for x in wave)
 with m.db() as c:
  c.executemany("UPDATE external_sources SET enabled=1,status='OK',last_success=?,last_attempt=?,next_due=? WHERE id=?",[(now-50,now-50,now+3600,'youtube.'+k) for k in old])
  c.execute("UPDATE external_sources SET enabled=0,status='paused' WHERE id=?",(paused,))
  c.execute('UPDATE youtube_budget SET cooldown=?',(now+90,))
 assert 'youtube' in m.external_auto_activate(now)
 with m.db() as c:
  new=[c.execute('SELECT enabled,status,next_due,last_attempt FROM external_sources WHERE id=?',('youtube.'+k,)).fetchone() for k in wave]
  assert new==[(1,'pending',now+i*15,0) for i in range(2)],new
  assert c.execute('SELECT enabled,status FROM external_sources WHERE id=?',(paused,)).fetchone()==(0,'paused')
  assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()==(now+90,)
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(69,)
  assert c.execute("SELECT next_due FROM external_sources WHERE id=?",('youtube.'+old[1],)).fetchone()==(now+3600,)
 assert m.external_yt_reserve(now,1)
 assert sum(2*((86400+m.EXTERNAL_SPECS['youtube.'+x][3]-1)//m.EXTERNAL_SPECS['youtube.'+x][3])+1 for x in m.EXT_YT_CHANNELS)+len(m.EXT_YT_DISCOVERY)+2==2439
 assert 'youtube' not in m.external_auto_activate(now+1)
 print('PASS 2 live-confirmed new-only 6h channels, 0–15s stagger, preserve old pause/interval/cooldown, forecast2439<2500')

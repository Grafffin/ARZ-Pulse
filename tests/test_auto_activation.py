import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 assert m.external_auto_activate(1000)==[]
 # Installing a key is the only trigger; no external calls are made here.
 for name in ('forum-api.key','youtube-api.key'):
  p=m.DATA/name;p.write_text('a'*32);p.chmod(0o600)
 assert m.external_auto_activate(1000)==['forum','youtube']
 with m.db() as c:
  assert c.execute("SELECT id FROM external_sources WHERE id LIKE 'forum.%' ORDER BY next_due,id LIMIT 3").fetchall()==[('forum.3767',),('forum.results',),('forum.3630',)]
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
  before=c.execute("SELECT id,next_due FROM external_sources WHERE id LIKE 'youtube.%' ORDER BY id").fetchall()
 assert m.external_auto_activate(2000)==[]
 with m.db() as c:assert c.execute("SELECT id,next_due FROM external_sources WHERE id LIKE 'youtube.%' ORDER BY id").fetchall()==before
 m.external_forum_enable(False);m.external_yt_enable(False)
 assert m.external_auto_activate(3000)==[]
 with m.db() as c:
  assert c.execute("SELECT count(*) FROM external_sources WHERE enabled=1 AND (id LIKE 'forum.%' OR id LIKE 'youtube.%')").fetchone()==(0,)
  c.execute("UPDATE external_sources SET status='Нужен ключ / включение',last_attempt=0 WHERE id LIKE 'forum.%'")
  c.execute("UPDATE external_sources SET status='HTTP 403 — проверьте доступ' WHERE id='forum.results'")
 assert m.external_auto_activate(4000)==[]
 print('PASS initial protected key activation, priority order, idempotency, manual pause and denied provider never re-enabled')

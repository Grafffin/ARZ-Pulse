import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time())
 for provider in ('youtube','forum'):
  key=m.DATA/(provider+'-api.key');key.write_text('a'*32);key.chmod(0o600)
 ids=list(m.EXT_YT_CHANNELS);wave=['UCjXxI76prARLd0gI5IxsH9Q','UCwrNkeWwahveYd-osLhATMQ','UCFFg47yuqcbpGWX-V6LqcyA','UCVH0ZsRMDcVehTAhk6fsYVQ','UCfE0LhwdtKc-aUaVlyuhfUw','UCzbQOJYSIOtSxnnAqJvhD0w'];old='youtube.'+ids[0]
 with m.db() as c:
  c.executemany("UPDATE external_sources SET enabled=1,status='OK',last_success=?,last_attempt=?,next_due=? WHERE id=?",[(now-50,now-50,now+3600,'youtube.'+k) for k in ids if k not in wave])
  c.execute("UPDATE external_sources SET enabled=0,status='paused' WHERE id=?",(old,))
 assert 'youtube' in m.external_auto_activate(now)
 with m.db() as c:
  due=[c.execute('SELECT next_due FROM external_sources WHERE id=?',('youtube.'+k,)).fetchone()[0] for k in wave]
  assert due==[now+i*15 for i in range(6)],due
  assert c.execute('SELECT enabled,status FROM external_sources WHERE id=?',(old,)).fetchone()==(0,'paused')
  # Reproduce historical .33 12m delay on untouched active wave3, with one attempted and one paused.
  c.execute("DELETE FROM external_schedule_migrations WHERE name='wave3_initial_stagger_v1'")
  for k in wave:c.execute('UPDATE external_sources SET next_due=? WHERE id=?',(now+720,'youtube.'+k))
  c.execute("UPDATE external_sources SET status='paused',enabled=0 WHERE id=?",('youtube.'+wave[0],))
  c.execute("UPDATE external_sources SET last_attempt=?,failures=1 WHERE id=?",(now,'youtube.'+wave[1]))
  c.execute('UPDATE youtube_budget SET cooldown=?',(now+600,))
 m.external_auto_activate(now+10)
 with m.db() as c:
  a=[c.execute('SELECT next_due FROM external_sources WHERE id=?',('youtube.'+k,)).fetchone()[0] for k in wave]
  assert a[:2]==[now+720,now+720] and a[2:]==[now+10+i*15 for i in range(2,6)],a
  assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()[0]==now+600
 m.external_auto_activate(now+20)
 with m.db() as c:assert c.execute('SELECT count(*) FROM external_schedule_migrations').fetchone()[0]==1
 print('PASS new-only stagger, one-time repair, untouched status only, preserve manual pause/attempt/cooldown')

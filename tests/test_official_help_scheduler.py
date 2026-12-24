"""First-party poll priority regression, no actual network requests."""
import importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());m.time.time=lambda:now
 m.external_allowed=lambda *a:True
 calls=[];status=200
 html=b'<a href="/hc/arizona-rp/articles/123456-test"><h3>Update</h3><p>Example body longer than 25 characters.</p></a>'
 def get(url,etag='',modified=''):
  calls.append((url,etag,modified));return status,{'ETag':'test-etag'},html if status==200 else b''
 m.external_get=get
 patch=m.EXTERNAL_SPECS['official.patchnotes'][2];updates=m.EXTERNAL_SPECS['official.updates'][2]
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=0")
  c.execute("UPDATE external_sources SET enabled=1,next_due=? WHERE id='arzhub.changes'",(now-8000,))
  c.execute("UPDATE external_sources SET enabled=1,next_due=?,baseline=1,etag='old' WHERE id='official.patchnotes'",(now-10,))
  c.execute("UPDATE external_sources SET enabled=1,next_due=?,status='HTTP 429' WHERE id='official.updates'",(now+60,))
 # Older backlog must not displace the due official listing in the reserved slot.
 assert m.external_tick(prefer_official=True) and calls==[(patch,'','')],calls
 with m.db() as c:
  row=m.official_help_poll_summary(c,now)
  assert row['official.patchnotes']['body_count']==1 and row['official.patchnotes']['due_in_seconds']==1800,row
  assert row['official.updates']['due_in_seconds']==60 and row['official.updates']['status']=='HTTP 429'
  # Isolate both official sources now. A reserved slot cannot retry early.
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='arzhub.changes'")
 assert not m.external_tick(prefer_official=True) and len(calls)==1
 now+=61
 assert m.external_tick(prefer_official=True) and calls[-1][0]==updates
 now+=1800;status=304
 assert m.external_tick(prefer_official=True) and calls[-1]==(patch,'test-etag',''),calls
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=0,status='SECRET_RAW ERROR' WHERE id='official.updates'")
  snapshot=list(c.iterdump());r=m.official_help_poll_summary(c,now)
  assert snapshot==list(c.iterdump()) and 'SECRET_RAW' not in json.dumps(r)
  assert r['official.updates']['enabled'] is False and r['official.updates']['due_in_seconds'] is None
 assert not m.external_tick(prefer_official=True)
 print('Official scheduling PASS: regular slot prioritizes due listing, preserves 30m interval, disabled/retry guard, 304, redacted read-only health; $0')

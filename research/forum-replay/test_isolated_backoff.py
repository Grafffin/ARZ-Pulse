"""Run against explicitly staged backoff candidate only; fixtures, zero HTTP."""
import importlib.util,json,pathlib,shutil,sys,tempfile,time,types
assert len(sys.argv)==2,'pass candidate app.py path'
app=pathlib.Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2(app,d/'app.py')
 (d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 real=time.time
 def at(t):m.time.time=lambda:t
 def cd():
  with m.db() as c:return c.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]
 s1,s2='forum.3767','forum.3630'
 # Malformed 200 response: source is delayed but other source can proceed in one normal slot.
 at(now);m.external_forum_request=lambda *a:(200,{},b'not json')
 assert m.external_forum_tick(s1,m.EXTERNAL_SPECS[s1][2],now)
 assert cd()<=now
 with m.db() as c:
  assert c.execute('SELECT next_due FROM external_sources WHERE id=?',(s1,)).fetchone()[0]>=now+3600
  assert c.execute('SELECT count FROM forum_error_counts WHERE stage=? AND reason=?',('listing','json_decode')).fetchone()==(1,)
 at(now+15);m.external_forum_request=lambda *a:(200,{},json.dumps({'status':'success','data':[dict(thread_id=901,thread_title='fixture case',is_closed=True,last_message_date=now-10)]}).encode())
 assert m.external_forum_tick(s2,m.EXTERNAL_SPECS[s2][2],now+15)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_entries WHERE remote_id='901'").fetchone()[0]==1
 # True network problem triggers short global backoff; other endpoint not requested.
 at(now+30);m.external_forum_request=lambda *a:(_ for _ in ()).throw(TimeoutError('fixture'))
 assert m.external_forum_tick(s2,m.EXTERNAL_SPECS[s2][2],now+30)
 assert cd()==now+90
 at(now+45);m.external_forum_request=lambda *a:(_ for _ in ()).throw(AssertionError('unexpected request'))
 assert m.external_forum_tick(s1,m.EXTERNAL_SPECS[s1][2],now+45)
 assert cd()==now+90
 # Real 429 semantics preserved; never shorten an existing longer cooldown.
 def provider(*a):
  with m.db() as c:c.execute('UPDATE forum_budget SET cooldown=? WHERE id=1',(now+600,))
  return 429,{'Retry-After':'120'},b''
 at(now+90);m.external_forum_request=provider
 assert m.external_forum_tick(s1,m.EXTERNAL_SPECS[s1][2],now+90)
 assert cd()==now+600
 m.time.time=real
 print('PASS schema error isolated; next normal source slot succeeds, actual network backoff, 429 max preserved; no network')

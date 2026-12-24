import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time());sid='forum.results'
 b=next(sid for sid,spec in m.EXT_FORUM_CONFIG.items() if spec['server']=='Phoenix' and spec['kind']=='result')
 def entry(server='Drake',title='Аукцион',url='https://forum.arizona-rp.com/threads/111/post-888'):
  return ('888',title,url,'2026-12-23',server+' · Непроверенный поисковый фрагмент · Аукцион завершён')
 def states():
  with m.db() as c:return c.execute("SELECT event_id,revision,verification,fingerprint FROM editorial_events ORDER BY event_id").fetchall()
 def pending():
  with m.db() as c:return c.execute("SELECT event_id FROM editorial_dirty ORDER BY event_id").fetchall()
 m.external_save(sid,[entry()],{},now);assert m.editorial_reconcile(now)==1
 init=states()
 for i in range(1,21):
  m.external_save(sid,[entry()],{},now+i);assert pending()==[];assert m.editorial_reconcile(now+i)==0
 assert states()==init
 with m.db() as c:
  assert c.execute("SELECT last_seen,revision FROM external_entries WHERE provider='forum_result' AND remote_id='888'").fetchone()==(now+20,1)
  assert c.execute("SELECT last_seen FROM external_refs WHERE source_id=? AND remote_id='888'",(sid,)).fetchone()==(now+20,)
  assert c.execute("SELECT value FROM counters WHERE name='editorial_intake_unchanged'").fetchone()==(20,)
 # New ref changes scope despite unchanged revision; duplicate ref no-op.
 m.external_save(b,[entry('Phoenix')],{},now+21);assert pending()==[('forum:111',)]
 assert m.editorial_reconcile(now+21)==1 and states()[0][2]=='conflict'
 m.external_save(b,[entry('Phoenix')],{},now+22);assert pending()==[]
 # Metadata revision change must remain dirty. Existing dirty must not be cleared by a repeat.
 m.external_save(b,[entry('Phoenix','Исправлено')],{},now+23)
 m.external_save(b,[entry('Phoenix','Исправлено')],{},now+24)
 assert pending()==[('forum:111',)] and m.editorial_reconcile(now+24)==1
 with m.db() as c:
  m.editorial_mark_post(c,'forum_result','888',now+25)
 assert pending()==[('forum:111',)] and m.editorial_reconcile(now+25)==1
 # Remove membership only in fixture, repeated observation must restore.
 with m.db() as c:c.execute("DELETE FROM editorial_members WHERE provider='forum_result' AND remote_id='888'")
 m.external_save(b,[entry('Phoenix','Исправлено')],{},now+26);assert pending()==[('forum:111',)]
 m.editorial_reconcile(now+26)
 # Invalid URL withdraws old identity; next valid observation restores correct membership.
 m.external_save(b,[entry('Phoenix','Исправлено','https://invalid.example/')],{},now+27)
 assert pending()==[('forum:111',)] and m.editorial_reconcile(now+27)==1 and states()[0][2]=='unavailable'
 m.external_save(b,[entry('Phoenix','Исправлено','https://forum.arizona-rp.com/threads/222/post-888')],{},now+28)
 assert pending()==[('forum:222',)] and m.editorial_reconcile(now+28)==1
 # Non-forum exact repeat and real changes work, no automatic publication.
 official=('123456789','Патч','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch')
 m.external_save('official.patchnotes',[official],{},now+29);assert m.editorial_reconcile(now+29)==1
 m.external_save('official.patchnotes',[official],{},now+30);assert pending()==[]
 m.external_save('official.patchnotes',[(official[0],'Правка',official[2])],{},now+31);assert pending()==[('official:123456789',)]
 print('PASS unchanged repeats avoid dirty, last_seen preserved; new refs, conflicts, edits, dirty preservation, missing membership, invalid/changed identity, official metadata')

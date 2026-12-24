"""Reproducible, offline synthetic replay. Run with prior and new app.py paths.
No real DB, media, API keys, or network. Timings are local, not VPS."""
import pathlib, tempfile, shutil, importlib.util, types, sys, time, statistics, json, hashlib, datetime
sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
NOW=int(time.time())
def bench(src):
 with tempfile.TemporaryDirectory() as d:
  p=pathlib.Path(d);shutil.copy2(src,p/'app.py');(p/'telegram-sources.json').write_text('{"sources":[]}')
  spec=importlib.util.spec_from_file_location('fixture_app',p/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
  key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
  now=NOW;stamp=datetime.datetime.fromtimestamp(now-1,datetime.timezone.utc).isoformat()
  entries=[(str(t),'Фиктивная жалоба '+str(t),f'https://forum.arizona-rp.com/threads/{t}/',stamp,'Drake · Жалоба: заявление, не доказанный факт · Закрыта') for t in range(1001,1101)]
  m.external_save('forum.3630',entries,{},now)
  while m.editorial_reconcile(now):pass
  timings=[];save=[];dirty=0;reconciled=0
  for i in range(1,41):
   t=time.perf_counter();m.external_save('forum.3630',entries,{},now+i);save.append((time.perf_counter()-t)*1000)
   with m.db() as c:dirty+=c.execute('SELECT count(*) FROM editorial_dirty').fetchone()[0]
   while True:
    n=m.editorial_reconcile(now+i);reconciled+=n
    if not n:break
   timings.append((time.perf_counter()-t)*1000)
  with m.db() as c:
   state=[c.execute('SELECT '+cols+' FROM '+table+' ORDER BY 1,2').fetchall() for table,cols in [('external_entries','provider,remote_id,title,url,revision,baseline,published_label,flags'),('external_refs','source_id,provider,remote_id'),('editorial_events','event_id,kind,title,scope,verification,revision,fingerprint,evidence'),('editorial_history','event_id,revision,verification,evidence')]]
  def stats(x):return {'p50_ms':round(statistics.median(x),3),'p95_ms':round(sorted(x)[int(.95*(len(x)-1))],3)}
  return {'version':m.APP_VERSION,'iterations':len(timings),'rows_per_listing':len(entries),'enqueue_count':dirty,'reconciled':reconciled,'save':stats(save),'save_plus_reconcile':stats(timings),'state_sha256':hashlib.sha256(json.dumps(state,ensure_ascii=False,sort_keys=True).encode()).hexdigest()}
if __name__=='__main__':
 assert len(sys.argv)==3,'usage: benchmark_editorial_intake.py old-app.py new-app.py'
 a,b=[bench(src) for src in sys.argv[1:]]
 assert a['state_sha256']==b['state_sha256'],(a,b)
 print(json.dumps({'before':a,'after':b},ensure_ascii=False,indent=2))

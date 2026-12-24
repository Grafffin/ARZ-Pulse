import os,tempfile,pathlib,shutil,sys,types,importlib.util,time,sqlite3,json,statistics
nrefs=int(sys.argv[1]) if len(sys.argv)>1 else 15
assert 1<=nrefs<=2707
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());root='https://forum.arizona-rp.com/';channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  entries=[];members=[];events=[]
  for i in range(10000):
   tid=str(i+10000);eid='forum:'+tid;url=root+'threads/'+tid+'/'
   entries.append(('forum_thread',tid,'fixture',url,now,now,1,1,'2026-12-24','Drake'))
   members.append(('forum_thread',tid,eid));events.append((eid,'complaint','fixture','Drake','needs_review',1,now,now,'fixture',json.dumps([dict(provider='forum_thread',id=tid,revision=1,url=url)])))
  c.executemany('INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?,?)',entries)
  c.executemany('INSERT INTO editorial_members VALUES(?,?,?)',members)
  c.executemany('INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?)',events)
 with m.external_yt_db() as y:
  entries=[];checks=[];refs=[];citations=[]
  for i in range(2707):
   vid=f'Video{i:06}';entries.append(('youtube',vid,'Arizona RP fixture','https://www.youtube.com/watch?v='+vid,now,now,1,1,'2026-12-24','fixture'));checks.append((vid,1,now,'ok'));refs.append((sid,'youtube',vid))
   if i<nrefs:citations.append((vid,str(i+10000),'',1,now))
  y.executemany('INSERT INTO external_entries VALUES(?,?,?,?,?,?,?,?,?,?)',entries)
  y.executemany('INSERT INTO youtube_description_check(video_id,revision,checked,state) VALUES(?,?,?,?)',checks)
  y.executemany('INSERT INTO external_refs(source_id,provider,remote_id) VALUES(?,?,?)',refs)
  y.executemany('INSERT INTO youtube_forum_citations VALUES(?,?,?,?,?)',citations)
 with m.db() as c:
  m.external_yt_attach(c);measure=[]
  for i in range(15):
   start=time.perf_counter();count=m.editorial_youtube_match_count(c,now);measure.append((time.perf_counter()-start)*1000);assert count==nrefs,count
  diagnostics=[]
  for i in range(15):
   start=time.perf_counter();counts=m.editorial_youtube_diagnostic_counts(c,now);diagnostics.append((time.perf_counter()-start)*1000);assert counts=={'matched':nrefs},counts
  print('diagnostic counts',round(statistics.median(diagnostics),3),'ms median',round(max(diagnostics),3),'ms max')
 print(f'synthetic 10000 events/2707 videos/{nrefs} citations:',round(statistics.median(measure),3),'ms median',round(max(measure),3),'ms max')
 start=time.perf_counter();rows,total,*_=m.editorial_rows({'focus':['yt_refs']});assert total==nrefs;print('page SQL',round((time.perf_counter()-start)*1000,3),'ms',total)

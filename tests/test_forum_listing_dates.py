import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());sid='forum.3767';url=m.EXTERNAL_SPECS[sid][2]
 def row(i,date):
  return {'thread_id':1000+i,'thread_title':f'Аукцион {i}','prefix':'','is_closed':False,'last_message_date':date}
 def raw(rows):return json.dumps({'status':'success','data':rows}).encode()
 bad='opaque-secret-not-a-date'
 rows=[row(i,date) for i,date in enumerate([now,str(now),None,bad,False,-1,4102444801,'4102444801',0])]
 issues={};entries=m.external_forum_list(raw(rows),True,'Drake',issues)
 assert len(entries)==9 and entries[0][3]==entries[1][3] and all(not e[3] for e in entries[2:])
 assert issues=={'forum_date_numeric_string':1,'forum_date_missing':1,'forum_date_type':2,'forum_date_range':3},issues
 m.external_forum_request=lambda *a:(200,{},raw(rows))
 assert m.external_forum_tick(sid,url,now)
 with m.db() as c:
  actual=c.execute("SELECT remote_id,published_label FROM external_entries WHERE provider='forum_thread' ORDER BY remote_id").fetchall()
  assert len(actual)==9 and all(not d for _,d in actual[2:]),actual
  status,success=c.execute('SELECT status,last_success FROM external_sources WHERE id=?',(sid,)).fetchone()
  assert status=='OK · даты: 6 неизвестно, 1 преобразовано' and success>=now
  assert c.execute('SELECT cooldown FROM forum_budget').fetchone()[0]<=now
  counts=dict(c.execute("SELECT reason,count FROM forum_error_counts WHERE stage='listing'"))
  assert counts==issues and bad not in repr(counts)
 # Search adapters behave consistently, never infer a freshness date from fetch time.
 for fn,record in [
  (m.external_forum_start,{'thread_id':1000,'title':'Аукцион','url':'https://forum.arizona-rp.com/threads/1000/','create_date':None}),
  (m.external_forum_results,{'thread_id':1000,'title':'Аукцион','url':'https://forum.arizona-rp.com/threads/1000/post-2222','snippet':'Аукцион завершен','create_date':bad})]:
  errors={};e=fn(raw([record]),'Drake',errors);assert len(e)==1 and e[0][3]=='' and len(errors)==1
 # Strict identity and other metadata validation are still atomic, not silently swallowed.
 for invalid in [dict(row(10,now),thread_id=False),dict(row(10,now),is_closed='no'),dict(row(10,now),thread_title=1)]:
  try:m.external_forum_list(raw([rows[0],invalid]),True,'Drake')
  except ValueError:pass
  else:raise AssertionError('invalid metadata accepted')
 # A missing date will not give a new event a source freshness bonus.
 assert m.editorial_source_stamp('',now)==0 and m.editorial_priority('auction','needs_review',0,0,now)<=35
 print('PASS 9 rows retained with six unknown dates, one lossless normalization; no cooldown/no raw value; strict identity and source freshness')

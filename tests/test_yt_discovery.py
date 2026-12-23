import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'youtube-api.key';k.write_text('a'*32);k.chmod(0o600);m.capacity=lambda:True
 now=int(time.time())
 assert len(m.EXT_YT_CHANNELS)==58
 # Old sources enabled, untouched additions remain initial; a manually paused old source remains paused.
 active=list(m.EXT_YT_CHANNELS)[:23];paused='youtube.'+active[0]
 with m.db() as c:
  c.executemany("UPDATE external_sources SET enabled=1,status='OK',last_success=? WHERE id=?",[(now,'youtube.'+x) for x in active])
  c.execute("UPDATE external_sources SET enabled=0,status='paused' WHERE id=?",(paused,))
 assert m.external_auto_activate(now)==['youtube']
 with m.db() as c:
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS)-1,)
  assert c.execute('SELECT status FROM external_sources WHERE id=?',(paused,)).fetchone()==('paused',)
 assert sum(2*((86400+m.EXTERNAL_SPECS['youtube.'+x][3]-1)//m.EXTERNAL_SPECS['youtube.'+x][3])+1 for x in m.EXT_YT_CHANNELS)+len(m.EXT_YT_DISCOVERY)+2<2500
 cid='UC'+'a'*22;calls=[]
 def req(method,params,key):
  calls.append((method,params));return [dict(id=cid,snippet=dict(title='Fixture Channel',description='DO NOT STORE'))]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now)
 assert calls[0][0]=='channels' and len(set(calls[0][1])&{'id','forHandle','forUsername'})==1
 rows=m.external_yt_discovery_rows();assert sum(x[1]=='resolved' for x in rows)==1 and 'DO NOT STORE' not in repr(rows)
 with m.db() as c:assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(1,)
 # Reserved scheduler turns keep new YouTube checks from being starved by the 332-node forum scan.
 fkey=m.DATA/'forum-api.key';fkey.write_text('b'*32);fkey.chmod(0o600);m.external_forum_enable(True)
 f='forum.3767';yt='youtube.'+active[1];m.capacity=lambda:True
 with m.db() as c:
  c.execute('UPDATE external_sources SET next_due=?',(now+86400,))
  c.execute('UPDATE external_sources SET next_due=? WHERE id=?',(now-1000,f))
  c.execute('UPDATE external_sources SET next_due=? WHERE id=?',(now-100,yt))
 picked=[]
 m.external_forum_tick=lambda sid,url,now:picked.append(sid) or True
 m.external_yt_tick=lambda sid,now:picked.append(sid) or True
 assert m.external_tick(True) and m.external_tick(False) and picked==[yt,f]
 assert m.external_yt_discovery_parse([])==('not_found','','')
 for bad in ([dict(id='invalid',snippet=dict(title='x'))],[dict(id=cid,snippet=dict(title='x')),dict(id=cid,snippet=dict(title='y'))]):
  try:m.external_yt_discovery_parse(bad);assert False
  except ValueError:pass
 m.external_yt_enable(False);assert not m.external_yt_discovery_tick(now+1)
 m.external_yt_purge(now+m.EXT_YT_TTL+1)
 assert not any(x[2] for x in m.external_yt_discovery_rows())
 print('PASS 58 channels, expansion preserves pause, budget under reserve, exact handle lookup, one unit, TTL, invalid result and global pause')

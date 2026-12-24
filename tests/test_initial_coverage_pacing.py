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
 m.external_yt_enable(True);m.external_forum_enable(True)
 m.resource_snapshot=lambda:{'state':'normal'}
 with m.db() as c:c.execute('UPDATE external_sources SET next_due=?',(now+86400,))
 assert m.external_worker_delay(now)==30
 old='youtube.'+next(iter(m.EXT_YT_CHANNELS));new='youtube.UCFFg47yuqcbpGWX-V6LqcyA';forum='forum.3767'
 with m.db() as c:
  c.execute("UPDATE external_sources SET next_due=?,last_success=?,status='OK' WHERE id=?",(now-1000,now-2000,old))
  c.execute("UPDATE external_sources SET next_due=?,last_success=0,status='pending' WHERE id=?",(now-10,new))
  c.execute("UPDATE external_sources SET next_due=?,last_success=0,status='pending' WHERE id=?",(now-10,forum))
 assert m.external_worker_delay(now)==15
 picked=[];m.external_yt_tick=lambda sid,now:picked.append(sid) or True
 assert m.external_tick(True) and picked==[new]
 # Still no bypass of global rate: reservations must be >=15 seconds apart.
 assert m.external_forum_reserve(now)[0]=='fetch'
 assert m.external_forum_reserve(now+14)==('wait',now+15)
 assert m.external_forum_reserve(now+15)[0]=='fetch'
 with m.db() as c:
  c.execute('UPDATE forum_budget SET cooldown=?',(now+600,))
  c.execute('UPDATE youtube_budget SET cooldown=?',(now+600,))
 assert m.external_worker_delay(now)==30
 with m.db() as c:c.execute('UPDATE youtube_budget SET cooldown=0')
 assert m.external_worker_delay(now)==15
 m.resource_snapshot=lambda:{'state':'heavy_paused'}
 assert m.external_worker_delay(now)==30
 m.resource_snapshot=lambda:{'state':'normal'}
 with m.db() as c:c.execute("UPDATE external_sources SET last_success=?,status='OK' WHERE id=?",(now,new))
 assert m.external_worker_delay(now)==30
 total=sum(2*((86400+m.EXTERNAL_SPECS['youtube.'+x][3]-1)//m.EXTERNAL_SPECS['youtube.'+x][3])+1 for x in m.EXT_YT_CHANNELS)+len(m.EXT_YT_DISCOVERY)+2
 assert len(m.EXT_YT_CHANNELS)==68 and total==2421 and total<2500
 print('PASS 68 channels, forecast 2421, pending prioritization, guarded 15s initial pace, no rate/cooldown bypass, normal steady 30s')

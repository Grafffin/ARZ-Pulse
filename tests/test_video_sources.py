import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time())
 def stamp(n):return datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
 k=m.DATA/'youtube-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_yt_enable(True)
 a,b=list(m.EXT_YT_CHANNELS)[:2];ida,idb='Abcdef12345','Bbcdef12345'
 for channel,ident,date,label in [(a,ida,now-10,'Аризона'),(b,idb,now-86400*40,'Проверить игру')]:
  assert m.external_yt_save('youtube.'+channel,[(ident,'тест','https://www.youtube.com/watch?v='+ident,stamp(date),label)],[ident],now)
 rid='a'*32;m.external_save('rutube.51080761',[(rid,'ТЕСТ 100%','https://rutube.ru/video/'+rid+'/',stamp(now-1000),'Аризона')],{},now)
 def q(**kwargs):return m.video_rows({k:[str(v)] for k,v in kwargs.items()})
 rows,n,_=q();assert n==3 and rows[0][1]==ida and rows[-1][1]==idb and rows[0][12].endswith(m.EXT_YT_CHANNELS[a])
 assert q(source='youtube.'+b)[1]==1 and q(source='rutube.51080761')[1]==1
 assert q(game='arizona')[1]==2 and q(game='unknown')[1]==1
 assert q(fresh='day')[1]==2 and q(fresh='archive')[1]==1
 assert q(q='%')[1]==1 and q(q='тЕСТ')[1]==3
 with m.external_yt_db() as y:assert y.execute('SELECT max(revision) FROM external_entries').fetchone()==(1,)
 print('PASS video source/author, actual dates, cross-provider filter, literal search, no content revision caused by view')

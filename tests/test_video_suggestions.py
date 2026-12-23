import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());m.capacity=lambda:True
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 def stamp(n):return datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
 def ent(i,title,server,ts):return (str(i),title,f'https://forum.arizona-rp.com/threads/{i}/',stamp(ts),server+' · Аукционная тема · Закрыта')
 m.external_save('forum.3767',[ent(111,'Аукцион отеля','Drake',now-500),ent(112,'Аукцион отеля','Drake',now-60*86400)],{},now)
 other=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['server']!='Drake' and v['kind']=='auction');sv=m.EXT_FORUM_CONFIG[other]['server']
 m.external_save(other,[ent(113,'Аукцион отеля',sv,now-300)],{},now)
 m.editorial_reconcile(now)
 vid='a'*32;m.external_save('rutube.51080761',[(vid,'Drake: аукцион отеля','https://rutube.ru/video/'+vid+'/',stamp(now),'Аризона')],{},now)
 manifest=dict(version='0.1',rights='owner',input_sha256='a'*64,duration=15,candidates=[dict(id=1,start=2,end=10,topics=['аукцион','отель'],low_confidence=False)])
 m.video_change('rutube',vid,1,'review',manifest=json.dumps(manifest))
 results=m.editorial_video_suggestions('rutube',vid,1)
 assert [r[1] for r in results]==['forum:111'],results
 assert m.editorial_video_suggestions('rutube',vid,2)==[]
 assert m.video_event_rows(event_id='forum:111')==[] # suggestion never creates association
 print('PASS server/type/topic match, old and other-server exclusions, unknown segment, no auto-link')

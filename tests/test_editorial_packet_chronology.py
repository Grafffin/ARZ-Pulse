import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,threading,urllib.request,base64,urllib.parse
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(datetime.datetime(2026,12,24,1,tzinfo=datetime.timezone.utc).timestamp())
 assert m.editorial_packet_date('2026-12-23',now)==dict(day='2026-12-23',time_utc=None,precision='day')
 assert m.editorial_packet_date('2026-12-24T00:15:00+04:00',now)==dict(day='2026-12-23',time_utc='20:15:00',precision='second')
 assert m.editorial_packet_date('2026-12-23T12:05:00',now)==dict(day='2026-12-23',time_utc=None,precision='timezone_unknown')
 for bad in (None,'not-a-date','2026-02-31','2099-12-24','1970-01-01','2026-12-24T23:59:00Z'):assert m.editorial_packet_date(bad,now) is None,bad
 refs=[dict(id=1,evidence=[dict(provider='forum_thread',event_id='forum:111',source_date='2026-12-23'),dict(provider='forum_candidate',event_id='forum:111',source_date='2026-12-23')]),
  dict(id=2,evidence=[dict(provider='forum_result',event_id='forum:222',source_date='2026-12-23T19:00:00Z',direct_result=dict(date='2026-12-23T19:00:00Z'))]),
  dict(id=3,evidence=[dict(provider='forum_reply_reference',event_id='forum:222',source_date='2026-12-24T00:15:00+04:00')]),
  dict(id=4,evidence=[dict(provider='official_help',event_id='official:123456',source_date=None)]),
  dict(id=5,evidence=[dict(provider='forum_thread',event_id='forum:111',source_date='invalid')])]
 video=[dict(url='https://www.youtube.com/watch?v=Abcdef12345',publication_date='2026-12-22T13:00:00Z',events=[dict(event_id='forum:111')]),dict(url='https://www.youtube.com/watch?v=Abcdef12345',publication_date='2026-12-22T13:00:00Z',events=[dict(event_id='forum:222')])]
 t=m.editorial_packet_timeline(refs,video,now)
 assert t['dated_count']==4 and t['undated_count']==2 and not t['truncated']
 assert t['dated'][0]['video_pointer_ids']==[1,2] and set(t['dated'][0]['event_ids'])=={'forum:111','forum:222'}
 assert [x['reference_id'] for x in t['dated']]==[None,2,3,1]
 assert set(t['dated'][1]['date_kinds'])=={'search_post_date','direct_result_date'}
 assert set(t['dated'][3]['date_kinds'])=={'thread_last_activity','search_thread_date'}
 assert t['dated'][3]['date']['time_utc'] is None
 # Integration with actual selected-event route and HTML, not fabricated event dates.
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 def entry(i,date):return (str(i),f'Аукцион {i}',f'https://forum.arizona-rp.com/threads/{i}/',date,'Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry(111,'2026-12-23'),entry(222,'')],{},int(time.time()));m.editorial_reconcile(int(time.time()))
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 packet=m.editorial_packet('forum:111',1,['forum:222@1']);assert packet['source_chronology']['dated_count']==1 and packet['source_chronology']['undated_count']==1 and not packet['publication_ready']
 from panel_ui import editorial_packet_html
 page=editorial_packet_html(packet,['forum:222@1'])
 assert 'Хронология источников' in page and 'не время игровых событий' in page and 'Без даты · 1' in page and 'время не указано' in page
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 path='/editorial-packet?'+urllib.parse.urlencode(dict(id='forum:111',revision=1,include='forum:222@1',format='json'))
 try:
  with urllib.request.urlopen(urllib.request.Request(base+path,headers=auth)) as r:assert json.loads(r.read())['source_chronology']['undated_count']==1
 finally:server.shutdown();server.server_close();th.join()
 print('PASS source chronology exact UTC/day/unknown, same URL and same date dedup, different kinds, videos publication separate, no derived event time, actual HTTP')

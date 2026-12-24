"""Public video metadata leads remain separate from verified events."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());article='https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def row(vid,title,age=90):return (vid,title,'https://www.youtube.com/watch?v='+vid,stamp(-age),'Аризона')
 with m.db() as c:
  sid1,sid2,sid3=[x[0] for x in c.execute("SELECT id FROM external_sources WHERE provider='youtube' AND id<>'youtube.UCXotYezBideUT6nfBryO1uw' ORDER BY id LIMIT 3")]
  c.execute("UPDATE external_sources SET enabled=1 WHERE id IN (?,?,?)",(sid1,sid2,sid3))
 entries=[row('V'+str(i).zfill(10),'Arizona RP: аукцион '+str(i)) for i in range(15)]
 entries += [row('unknown0001','Подробности'),row('unknown0002','Просто видео'),row('other000001','Black Russia: аукцион'),row('old00000001','Arizona RP: аукцион',8*86400),row('irrelevant1','Arizona RP: привет')]
 citations={x[0]:dict(forum={('123','456')},official=[('official_help',article)]) for x in entries[:15]}
 citations['unknown0001']=dict(forum=set(),official=[('official_help',article)])
 citations['other000001']=dict(forum={('123','456')},official=[('official_help',article)])
 assert m.external_yt_save(sid1,entries,[x[0] for x in entries],now,citations)
 second=[row('second00001','Arizona RP: новый сезон')]
 assert m.external_yt_save(sid2,second,[x[0] for x in second],now,{})
 third=[row('third000001','Arizona RP: новый сезон')]
 assert m.external_yt_save(sid3,third,[x[0] for x in third],now,{})
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(sid3,))
  m.external_yt_attach(c)
  c.execute("UPDATE yt.external_entries SET revision=2 WHERE remote_id='V0000000000'") # stale pointer, title still a lead
  out=m.editorial_newsdesk_read(c,now)
  assert not out['primary'] and not out['research'],out
  leads=out['video_leads'];ids={x['id'] for x in leads['items']}
  assert len(ids)==12 and 'second00001' in ids,ids
  assert not ids&{'unknown0002','old00000001','other000001','irrelevant1','third000001'}
  assert all(not x['content_verified'] and not x['publication_ready'] for x in leads['items'])
  assert any(x['pointers'] and article in [p['url'] for p in x['pointers']] for x in leads['items'])
  assert not out['publication_ready']
  # No untrusted external URLs or hidden description bodies reach HTML.
  from panel_ui import editorial_newsdesk_html
  html=editorial_newsdesk_html(out)
  assert 'Видеоразведка' in html and 'Непроверенный видеосигнал' in html and article in html
  assert 'third000001' not in html
  # Same video revision without a current description does not preserve links.
  assert not m.youtube_news_lead_pointers(c,'V0000000000',2,now)
  assert m.youtube_news_lead_pointers(c,'unknown0001',1,now)==[dict(kind='official_help',url=article)]
  c.execute("UPDATE yt.youtube_description_check SET state='absent' WHERE video_id='unknown0001'")
  new=m.video_priority_shortlist_read(c,now)
  assert not m.youtube_news_lead_pointers(c,'unknown0001',1,now)
  assert new['candidates']<leads['candidates']
  stats=m.editorial_visible_packet_summary(c,now)
  assert stats['video_leads']['candidates']==new['candidates'] and not stats['publication_ready']
  assert 'Arizona RP' not in json.dumps(stats,ensure_ascii=False)
 print('Video leads PASS: source enabled, current exact pointer, title-only research, channel diversity, old/unrelated exclusion, separate desk and aggregate; $0')

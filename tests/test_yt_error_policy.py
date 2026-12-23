import importlib.util,sys,types,tempfile,pathlib,shutil,time,io,json,urllib.error,email.message
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True)
 now=int(time.time());channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
 def err(code,method,*reasons,retry=''):
  headers=email.message.Message();headers['Retry-After']=retry
  raw=json.dumps({'error':{'message':'fixture-secret-not-save','errors':[{'reason':r} for r in reasons]}}).encode()
  return m.external_yt_http_error(urllib.error.HTTPError('https://example.test/secret?key=fixture-secret',code,'fixture',headers,io.BytesIO(raw)),method)
 cases=[(err(404,'playlistItems','playlistNotFound'),False),(err(403,'playlistItems','playlistItemsNotAccessible'),False),
 (err(403,'channels','channelForbidden'),False),(err(403,'videos','channelForbidden'),True),
 (err(403,'playlistItems','quotaExceeded'),True),(err(403,'playlistItems','not-allowlisted'),True),
 (err(403,'playlistItems','playlistItemsNotAccessible','quotaExceeded'),True),
 (err(429,'videos','rateLimitExceeded',retry='28800'),True),(err(401,'channels'),True)]
 for e,want in cases:
  assert m.external_yt_global_pause(e)==want
  assert 'fixture-secret' not in m.external_yt_error_status(e) and 'not-allowlisted' not in m.external_yt_error_status(e)
 def invoke(e):
  def failed(*args,**kwargs):raise e
  m.external_yt_collect=failed
  assert m.external_yt_tick(sid,now)
 with m.db() as c:c.execute('UPDATE youtube_budget SET cooldown=0')
 invoke(cases[1][0])
 with m.db() as c:
  status,due=c.execute('SELECT status,next_due FROM external_sources WHERE id=?',(sid,)).fetchone()
  assert 'playlistItemsNotAccessible' in status and due>=now+21600
  assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()[0]==0
 invoke(cases[4][0])
 with m.db() as c:
  assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()[0]>=now+21600
  c.execute('UPDATE youtube_budget SET cooldown=0')
 invoke(cases[7][0])
 with m.db() as c:
  assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()[0]>=now+28800
  assert 'fixture-secret' not in repr(c.execute('SELECT status FROM external_sources').fetchall())
 print('PASS scoped documented errors, unknown/mixed global pause, quota, Retry-After, no sensitive errors retained')

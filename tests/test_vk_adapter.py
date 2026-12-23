import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());m.capacity=lambda:True
 assert len(m.EXT_VK_HANDLES)==39 and not m.external_vk_key()
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'vk.%' AND enabled=1").fetchone()==(0,)
 try:m.external_vk_enable(True);assert False
 except ValueError:pass
 k=m.DATA/'vk-api.key';k.write_text('vk1.'+'a'*40);k.chmod(0o644);assert not m.external_vk_key();k.chmod(0o600);assert m.external_vk_key()
 # Deliberate key placement is not automatic mass activation.
 assert 'vk' not in m.external_auto_activate(now)
 m.external_vk_enable(True)
 handle='arizonastaterp';sid='vk.'+handle;gid=123
 good=dict(groups=[dict(id=gid,is_closed=0,type='page',screen_name=handle)])
 assert m.external_vk_group(good,handle)==gid
 for row in [dict(good['groups'][0],is_closed=1),dict(good['groups'][0],type='user')]:
  try:m.external_vk_group(dict(groups=[row]),handle);assert False
  except PermissionError:pass
 try:m.external_vk_group(dict(groups=[dict(good['groups'][0],screen_name='different')]),handle);assert False
 except ValueError:pass
 sample=dict(items=[dict(owner_id=-gid,from_id=-gid,id=1,date=now,text='Обновление https://example.org contact@example.org\nDO_NOT_COPY'),dict(owner_id=-gid,from_id=99,id=2,date=now,text='Personal visitor post'),dict(owner_id=-gid,from_id=-gid,id=3,date=now,text='Репост',copy_history=[dict(text='SECRET')])])
 out=m.external_vk_posts(sample,gid);assert len(out)==2 and 'DO_NOT_COPY' not in repr(out) and 'contact@example.org' not in repr(out) and 'SECRET' not in repr(out) and 'репост' in repr(out)
 calls=[]
 def req(method,params,key):
  calls.append((method,params));return good if method=='groups.getById' else sample
 m.external_vk_request=req
 assert m.external_vk_tick(sid,now) and len(calls)==2
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_entries WHERE provider='vk_wall'").fetchone()==(2,)
 assert m.external_vk_tick(sid,now+30) and len(calls)==3
 with m.db() as c:assert c.execute('SELECT count(*) FROM vk_calls').fetchone()==(3,)
 m.external_vk_request=lambda *args:(_ for _ in ()).throw(RuntimeError('VK 6'))
 assert m.external_vk_tick(sid,now+60)
 with m.db() as c:assert c.execute('SELECT cooldown FROM vk_budget').fetchone()[0]>=now+3600
 m.external_vk_request=lambda *args:(_ for _ in ()).throw(RuntimeError('VK 5'))
 assert m.external_vk_tick(sid,now+4000)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'vk.%' AND enabled=1").fetchone()==(0,)
 print('PASS 39 disabled by default, strict key mode, manual enable, open group identity, redacted public metadata, cached group, budget and refusal stops')

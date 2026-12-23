import importlib.util, tempfile, pathlib, sqlite3, base64, types, os, stat, unittest.mock as mock
path=pathlib.Path(__file__).resolve().parents[1]/'ops'/'arzpulse-deploy.py'
spec=importlib.util.spec_from_file_location('gateway',path);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)/'app';root.mkdir();(root/'data').mkdir()
 g.ROOT=root;g.BACKUPS=pathlib.Path(tmp)/'backups';g.BACKUPS.mkdir(mode=0o700)
 for name in g.ALLOWED:(root/name).write_text('value=1\n')
 with sqlite3.connect(root/'data/pulse.db') as c:c.execute('create table sample(x)');c.execute('insert into sample values(42)')
 ops=[];healthy=[True]
 def run(*args,check=True):
  ops.append(args);return types.SimpleNamespace(returncode=0,stdout='')
 g.run=run;g.prop=lambda n:{'User':'arzpulse','WorkingDirectory':str(root),'ActiveState':'active'}[n]
 g.panel=lambda:401;g.healthy=lambda:healthy[0]
 old_lstat=pathlib.Path.lstat
 def lstat(p,*a,**kw):
  st=old_lstat(p,*a,**kw)
  if p==g.BACKUPS:return types.SimpleNamespace(st_mode=st.st_mode,st_uid=0)
  return st
 def req(data,sha=None,name='app.py'):
  return {'action':'deploy','files':{name:base64.b64encode(data).decode()},'expected':{name:sha or g.digest((root/'app.py').read_bytes())}}
 with mock.patch.object(pathlib.Path,'lstat',lstat):
  try:g.deploy(req(b'value=2','0'*64));assert False
  except RuntimeError as e:assert 'STALE_BASE' in str(e)
  assert not ops
  try:g.deploy(req(b'invalid : :'));assert False
  except SyntaxError:pass
  assert not ops
  try:g.deploy(req(b'1',name='../other'));assert False
  except ValueError:pass
  assert not ops
  res=g.deploy(req(b'value=2\n'));assert res['result']=='DEPLOYED' and (root/'app.py').read_text()=='value=2\n'
  backup=g.BACKUPS/res['backup'];assert (backup/'app.py').read_text()=='value=1\n'
  with sqlite3.connect(backup/'pulse.db') as c:assert c.execute('select x from sample').fetchone()==(42,)
  assert g.deploy(req(b'value=2\n'))['result']=='NO_CHANGE'
  healthy[0]=False
  try:g.deploy(req(b'value=3\n'));assert False
  except RuntimeError as e:assert 'ROLLBACK_UNHEALTHY' in str(e)
  assert (root/'app.py').read_text()=='value=2\n'
  healthy[0]=True
  # Failed new startup, successful old startup.
  states=iter([False,True]);g.healthy=lambda:next(states)
  try:g.deploy(req(b'value=4\n'));assert False
  except RuntimeError as e:assert 'ROLLBACK_OK' in str(e)
  assert (root/'app.py').read_text()=='value=2\n'
  (root/'app.py').unlink();(root/'app.py').symlink_to(root/'panel_ui.py')
  try:g.read_file('app.py');assert False
  except OSError:pass
 print('PASS stale base, invalid syntax/path, valid deployment, real DB backup, no-change, rollback, unsafe symlink')

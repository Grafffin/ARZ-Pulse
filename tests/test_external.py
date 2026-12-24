import ast,asyncio,datetime,sqlite3,time,types,tempfile,pathlib,re,urllib.parse,urllib.request,urllib.error,urllib.robotparser,html.parser,email.utils
from panel_ui import external_table,header
root=tempfile.TemporaryDirectory()
def db():return sqlite3.connect(pathlib.Path(root.name)/'db.sqlite')
tree=ast.parse(pathlib.Path('app.py').read_text())
parts=[n for n in tree.body if (isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)) and n.name.startswith(('external_','ExternalNoRedirect','editorial_'))) or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and (t.id.startswith('EXT') or t.id in ('_ext_robots_cache','EDITORIAL_PROVIDERS')) for t in n.targets))]
with db() as c:c.execute('CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER)')
env=dict(globals(),capacity=lambda:True);exec(compile(ast.Module(body=parts,type_ignores=[]),'app.py','exec'),env)
init=env['external_init'];parse=env['external_parse_help'];save=env['external_save'];tick=env['external_tick'];toggle=env['external_toggle'];init();init();env['editorial_init']();toggle('arzhub.changes',False)
def q(sql,args=()):
 with db() as c:return c.execute(sql,args).fetchall()
p=pathlib.Path('patchnotes.txt');u=pathlib.Path('updates.txt')
if p.exists() and u.exists():
 a=parse(p.read_bytes());b=parse(u.read_bytes());print('LIVE FIXTURE',len(a),len(b),'unique',len({x[0] for x in a+b}),a[0][1],b[0][1]);assert len(a)==25 and len(b)==18
else:
 a=[('1796332734','Патч','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1796332734-patchnotes')];b=[('1796111324','Обновление','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1796111324-wintercrown')]
raw=b'<a href="/hc/arizona-rp/articles/123456-test"><h3>Test &amp; title</h3><p>body ignored</p></a><a href="https://evil.example/hc/arizona-rp/articles/123456-fake"><h3>bad</h3></a>'
assert parse(raw)==[('123456','Test & title','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-test')]
try:parse(b'<html>Access denied</html>');assert False
except ValueError:pass
print('PASS strict article links and headline-only extraction')
assert save('official.patchnotes',a,{'ETag':'one'},100);assert save('official.updates',b,{},100)
n=q('SELECT count(*) FROM external_entries')[0][0];assert q('SELECT count(*) FROM external_entries WHERE baseline=0')==[(0,)]
assert save('official.patchnotes',a,{'ETag':'one'},200);assert q('SELECT count(*) FROM external_entries')==[(n,)]
changed=[(a[0][0],'changed',a[0][2]),('9999999999','New','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/9999999999-new')]
assert save('official.patchnotes',changed,{},300);assert q('SELECT revision FROM external_entries WHERE remote_id=?',(a[0][0],))==[(2,)];assert q('SELECT baseline FROM external_entries WHERE remote_id="9999999999"')==[(0,)]
print('PASS baseline, duplicate scan, revisions and new entries')
toggle('official.patchnotes',False);assert not save('official.patchnotes',a,{},400)
toggle('official.patchnotes',True);toggle('official.updates',False)
env['external_allowed']=lambda *args:True;env['external_get']=lambda *args:(304,{},b'')
assert tick();assert q("SELECT status FROM external_sources WHERE id='official.patchnotes'")==[('304 unchanged',)]
toggle('official.patchnotes',True);env['external_allowed']=lambda *args:False;assert tick();assert q("SELECT enabled,status FROM external_sources WHERE id='official.patchnotes'")==[(0,'robots_denied')]
toggle('official.patchnotes',True);env['external_allowed']=lambda *args:True;env['external_get']=lambda *args:(429,{'Retry-After':'600'},b'')
assert tick();due=q("SELECT next_due FROM external_sources WHERE id='official.patchnotes'")[0][0];assert due>=int(time.time())+590
print('PASS pause during fetch, 304, robot denial and backoff')
links=[('<script>x</script>','javascript:alert(1)',100,100,1,0)]
ui=external_table([('official.patchnotes','<img>', 'https://chatwoot.arizona-rp.com/hc/arizona-rp/ru/categories/patchnotes',1,'OK',100,200,25)],links,'<input type=hidden name=csrf value=token>')
assert '<script>' not in ui and 'href="javascript:' not in ui and '&lt;img&gt;' in ui and 'name=csrf' in ui
assert '?page=external' in header('external',0,0,1,1,1,True)
print('PASS admin tab and escaping')
# Actual authenticated Panel HTTP entrypoint on an isolated empty test database.
import base64,importlib.util,sys,threading,urllib.request,urllib.error,shutil,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py')
 (d/'panel.password').write_text('fixture-password');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace()
 sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 server=mod.ThreadingHTTPServer(('127.0.0.1',0),mod.Panel)
 th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)
 auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=external');assert False
  except urllib.error.HTTPError as e:assert e.code==401
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=external',headers=auth));body=r.read().decode();assert r.status==200 and 'Внешние источники' in body and 'Официальные патчноуты' in body
  r=urllib.request.urlopen(urllib.request.Request(base+'/external-toggle',headers=auth,data=urllib.parse.urlencode({'csrf':mod.CSRF,'id':'official.patchnotes','enabled':'0'}).encode()))
  assert r.status==200 and 'paused' in r.read().decode()
  try:urllib.request.urlopen(urllib.request.Request(base+'/external-toggle',headers=auth,data=b'csrf=bad&id=official.patchnotes&enabled=1'));assert False
  except urllib.error.HTTPError as e:assert e.code==400
  with mod.db() as c:assert c.execute("SELECT enabled FROM external_sources WHERE id='official.patchnotes'").fetchone()==(0,)
  print('PASS actual HTTP Panel 401, authenticated new page, pause POST and CSRF rejection')
  health={'Host':'127.0.0.1:8788'}
  r=urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers=health));j=json.loads(r.read())
  assert r.status==200 and j['version']==mod.APP_VERSION and 'memory' in j and len(j['external'])==len(mod.EXTERNAL_SPECS) and sum(1 for x in j['external'] if x['enabled'])==4 and 'fixture-password' not in repr(j)
  for bad in ({'Host':'example.org'},{'Host':'127.0.0.1:8788','X-Forwarded-For':'203.0.113.1'}):
   try:urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers=bad));assert False
   except urllib.error.HTTPError as e:assert e.code==403
  print('PASS localhost-only health counters; proxied/wrong Host rejected')
 finally:server.shutdown();server.server_close();th.join()

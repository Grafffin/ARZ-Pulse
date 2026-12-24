"""Fixture-only HTTP entry point in a temporary app dir. No real service or data."""
import base64,importlib.util,json,os,pathlib,shutil,sys,tempfile,threading,types,unittest,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
class PreviewRoute(unittest.TestCase):
 def test_private_local_disabled_default(self):
  with tempfile.TemporaryDirectory() as temp:
   d=Path(temp)
   for f in ('app.py','panel_ui.py'):
    shutil.copy2(ROOT/f,d/f)
   (d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
   original={k:sys.modules.get(k) for k in ('telethon','radar','ocr','semantic')};oldflag=os.environ.pop('ARZPULSE_CASEV1_PREVIEW',None)
   sys.modules.update(telethon=types.SimpleNamespace(TelegramClient=None,events=None,errors=None),radar=types.SimpleNamespace(),ocr=types.SimpleNamespace(init=lambda db:None,status='fixture'),semantic=types.SimpleNamespace(status='fixture'))
   try:
    spec=importlib.util.spec_from_file_location('case_fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    server=ThreadingHTTPServer(('127.0.0.1',0),m.Panel);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
     base=f'http://127.0.0.1:{server.server_port}/editorial-case-v1-preview';auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
     def req(q='',headers=None):
      try:
       with urllib.request.urlopen(urllib.request.Request(base+q,headers=headers or {}),timeout=5) as r:return r.status,r.read(),r.headers
      except urllib.error.HTTPError as e:return e.code,e.read(),e.headers
     self.assertEqual(req()[0],401)
     self.assertEqual(req(headers={'Authorization':auth})[0],404)
     os.environ['ARZPULSE_CASEV1_PREVIEW']='synthetic-fixture-v1'
     self.assertEqual(req()[0],401)
     code,body,h=req('?format=json',{'Authorization':auth});self.assertEqual(code,200);self.assertEqual(json.loads(body)['decision']['state'],'draft');self.assertFalse(json.loads(body)['publication_ready']);self.assertEqual(h['Cache-Control'],'no-store')
     code,body,h=req('?format=json&scenario=unverified',{'Authorization':auth});self.assertEqual(code,200);self.assertEqual(json.loads(body)['decision']['state'],'research')
     code,body,h=req(headers={'Authorization':auth});self.assertEqual(code,200);self.assertIn('Синтетический стенд',body.decode());self.assertIn('default-src',h['Content-Security-Policy'])
     self.assertEqual(req(headers={'Authorization':auth,'X-Forwarded-For':'127.0.0.1'})[0],403)
     self.assertEqual(req('?scenario=real',{'Authorization':auth})[0],400)
    finally:server.shutdown();server.server_close();thread.join(timeout=2)
   finally:
    if oldflag is None:os.environ.pop('ARZPULSE_CASEV1_PREVIEW',None)
    else:os.environ['ARZPULSE_CASEV1_PREVIEW']=oldflag
    for k,v in original.items():
     if v is None:sys.modules.pop(k,None)
     else:sys.modules[k]=v
if __name__=='__main__':unittest.main()

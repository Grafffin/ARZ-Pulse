"""Authenticated owner read-only mode on actual local app route, no fixture writes."""
import base64,os,runpy,tempfile,threading,unittest,urllib.request,urllib.error
from unittest.mock import patch
f=runpy.run_path("tests/performance/bench_history.py")
class OwnerMode(unittest.TestCase):
 def test_auth_proxy_legacy_reads_no_fixture_writes(self):
  with tempfile.TemporaryDirectory() as root:
   m=f["fixture_app"](root);f["setup"](m,2,4)
   server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
   base=f"http://127.0.0.1:{server.server_port}"; auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
   def get(path,code=200,authenticated=True,body=None):
    h={"Host":"editorial.example.test","X-Forwarded-For":"192.0.2.1"}
    if authenticated:h["Authorization"]=auth
    try:
     with urllib.request.urlopen(urllib.request.Request(base+path,headers=h,data=body),timeout=10) as r:
      self.assertEqual(r.status,code);return r.read().decode()
    except urllib.error.HTTPError as ex:self.assertEqual(ex.code,code)
   try:
    with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"owner-readonly-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
     get("/",401,False);get("/editorial-workspace-v1",401,False)
     self.assertIn("рабочие данные · только чтение",get("/"))
     self.assertIn("Прежняя админка",get("/editorial-workspace-v1?section=radar"))
     self.assertIn("ARZ Pulse",get("/?page=feed"))
     get("/editorial-workspace-context-fixture",404)
     get("/editorial-workspace-queue",404,body=b"action=pilot")
     get("/editorial-workspace-review",404,body=b"action=note")
     self.assertFalse((m.DATA/"workspace-observed-queue-fixture.db").exists())
     self.assertFalse((m.DATA/"workspace-review-fixture.db").exists())
    with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):get("/editorial-workspace-v1",403)
   finally:server.shutdown();server.server_close();t.join();m.c.close()
if __name__=="__main__":unittest.main()

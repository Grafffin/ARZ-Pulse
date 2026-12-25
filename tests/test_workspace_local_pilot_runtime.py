"""Actual guarded local execution entry point, future timer due-check, no timer."""
import os,runpy,unittest,sqlite3,subprocess,sys,threading,concurrent.futures,base64,urllib.request,urllib.parse,urllib.error
from unittest.mock import patch
from cases.research.local_pilot_runtime import (run_local_pilot_cycle,run_local_manual_tick,fixture_cycle_lock,PilotBusy,FLAG)
from cases.research.observed_queue import ObservedQueue
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

class LocalPilotRuntime(unittest.TestCase):
 def setUp(self):
  self.f=P["Pilot"]("test_integrated_discovery_admission_two_cycles");self.f.setUp()
  self.m=self.f.m;self.path=self.f.path;self.now=self.f.now
  self.flags=patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":FLAG,"ARZPULSE_OBSERVED_QUEUE_PREVIEW":FLAG});self.flags.start()
 def tearDown(self):
  self.flags.stop();self.f.tearDown()
 def cycle(self,now=None,interval=0,read=None):
  return run_local_pilot_cycle(self.m,read or self.m.workspace_read_db,self.m.workspace_read_yt_attach,self.path,
          lambda:self.now if now is None else now,minimum_interval=interval)
 def test_same_actual_adapter_and_due_gate(self):
  before=self.f.counts();a=self.cycle(interval=300)
  self.assertEqual(a["state"],"completed");self.assertEqual(a["summary"]["admitted"],6);self.assertEqual(a["summary"]["reference_scan_state"],"observed")
  q=ObservedQueue(self.path,initialize=False);initial=q.last_cycle();self.assertEqual(initial["summary"],a["summary"])
  for stamp in (self.now,self.now+299):
   self.assertEqual(self.cycle(stamp,300,read=lambda:(_ for _ in ()).throw(AssertionError("not due")) )["state"],"not_due")
   self.assertEqual(q.last_cycle(),initial)
  self.assertEqual(self.cycle(self.now-1,300)["state"],"clock_regression")
  b=self.cycle(self.now+300,300);self.assertEqual(b["state"],"completed")
  self.assertEqual(q.capacity()["cycles"]["count"],2);self.assertEqual(self.f.counts(),before)
 def test_lock_serializes_threads_and_manual_tick(self):
  started=threading.Event();release=threading.Event()
  def reader():
   started.set()
   if not release.wait(5):raise RuntimeError("fixture_timeout")
   return self.m.workspace_read_db()
  with concurrent.futures.ThreadPoolExecutor(1) as pool:
   future=pool.submit(self.cycle,read=reader)
   self.assertTrue(started.wait(5))
   try:
    with self.assertRaises(PilotBusy):self.cycle()
    with self.assertRaises(PilotBusy):run_local_manual_tick(self.path,self.f.read,lambda:self.now)
    self.assertEqual(ObservedQueue(self.path,initialize=False).capacity()["cycles"]["count"],0)
   finally:release.set()
   self.assertEqual(future.result(10)["state"],"completed")
  self.assertEqual(ObservedQueue(self.path,initialize=False).capacity()["cycles"]["count"],1)
 def test_lock_released_after_exception_and_process_exit(self):
  with self.assertRaises(RuntimeError):
   with fixture_cycle_lock(self.path):raise RuntimeError("fixture")
  code="import sys,time;from cases.research.local_pilot_runtime import fixture_cycle_lock\nwith fixture_cycle_lock(sys.argv[1]):\n print('fixture-ready',flush=True);time.sleep(30)"
  child=subprocess.Popen([sys.executable,"-c",code,str(self.path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  try:
   import select
   self.assertTrue(select.select([child.stdout],[],[],5)[0]);self.assertEqual(child.stdout.readline().strip(),"fixture-ready")
   with self.assertRaises(PilotBusy):self.cycle()
  finally:
   child.terminate();child.communicate(timeout=5)
  self.assertEqual(self.cycle()["state"],"completed")
 def test_flag_path_and_nonregular_lock_refused(self):
  with patch.dict(os.environ,{"ARZPULSE_OBSERVED_QUEUE_PREVIEW":""}):
   with self.assertRaises(ValueError):self.cycle()
   self.assertFalse(self.path.exists())
  with self.assertRaises(ValueError):run_local_pilot_cycle(self.m,self.m.workspace_read_db,self.m.workspace_read_yt_attach,self.path.parent/"pulse.db",lambda:self.now)
  lock=self.path.parent/"workspace-observed-queue-fixture.pilot.lock";sentinel=self.path.parent/"safe-marker"
  sentinel.write_text("unchanged");lock.symlink_to(sentinel)
  with self.assertRaises(OSError):self.cycle()
  self.assertEqual(sentinel.read_text(),"unchanged");self.assertFalse(self.path.exists())
 def test_invalid_history_blocks_new_due_cycle(self):
  self.assertEqual(self.cycle()["state"],"completed")
  with sqlite3.connect(self.path) as c:c.execute("UPDATE observed_cycles SET summary='{}'")
  self.assertEqual(self.cycle(self.now+300,300)["state"],"cycle_history_invalid")
  self.assertEqual(ObservedQueue(self.path,initialize=False).capacity()["cycles"]["count"],1)
 def test_http_busy_returns_409_then_runs(self):
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  url=f"http://127.0.0.1:{server.server_port}/editorial-workspace-queue";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def post(action):
   data=urllib.parse.urlencode(dict(csrf=m.CSRF,action=action)).encode()
   return urllib.request.urlopen(urllib.request.Request(url,data=data,headers={"Authorization":auth}),timeout=10)
  try:
   with fixture_cycle_lock(self.path):
    for action in ("pilot","tick"):
     with self.assertRaises(urllib.error.HTTPError) as err:post(action)
     self.assertEqual(err.exception.code,409)
   self.assertFalse(self.path.exists())
   with post("pilot") as r:self.assertEqual(r.status,200)
   self.assertEqual(ObservedQueue(self.path,initialize=False).capacity()["cycles"]["count"],1)
  finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()

"""Owner-only ARZ Pulse demo: real editorial UI on a disposable synthetic DB.

No production config, API keys, collection, network clients, or media workers.
Only loopback and a small set of editorial routes; all source links are disabled.
"""
from pathlib import Path
import argparse,base64,os,re,runpy,socket,sys,tempfile,types,urllib.parse
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
def forbid(*args,**kwargs):raise RuntimeError("PREVIEW_EXTERNAL_ACCESS_DENIED")
def protect_network():
    original_connect=socket.socket.connect;original_ex=socket.socket.connect_ex;original_dns=socket.getaddrinfo
    def allowed(address):return isinstance(address,tuple) and address[0] in ("127.0.0.1","::1")
    def connect(self,address):
        if not allowed(address):return forbid()
        return original_connect(self,address)
    def connect_ex(self,address):
        if not allowed(address):return forbid()
        return original_ex(self,address)
    def dns(host,*args,**kwargs):
        if host not in ("127.0.0.1","::1","localhost",None):return forbid()
        return original_dns(host,*args,**kwargs)
    socket.socket.connect=connect;socket.socket.connect_ex=connect_ex;socket.getaddrinfo=dns

def prepare():
    os.chdir(ROOT);sys.path.insert(0,str(ROOT))
    # Windows has no POSIX resource module. Only the demo, never production.
    if sys.platform=="win32":
        try:import resource
        except ImportError:sys.modules["resource"]=types.SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:types.SimpleNamespace(ru_maxrss=0))
    try:import PIL
    except ImportError:
        # The preview serves text only; image processing is not permitted.
        sys.modules["PIL"]=types.SimpleNamespace(Image=types.SimpleNamespace(),ImageOps=types.SimpleNamespace())
    for k in tuple(os.environ):
        if k.startswith("ARZPULSE_") or k in ("OPENROUTER_API_KEY","AZKEY","TELEGRAM_API_ID","TELEGRAM_API_HASH"):os.environ.pop(k,None)
    os.environ.update(ARZPULSE_EDITORIAL_WORKSPACE="local-db-fixture-v1",ARZPULSE_OBSERVED_QUEUE_PREVIEW="local-db-fixture-v1")
    protect_network()
    base=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
    fixture=base["NoticePilot"]();fixture.setUp()
    m=fixture.m;now=fixture.now;peer=base["PEER"];msg=base["F"]["F"]["message"];source=base["F"]["F"]["source"]
    bench=base["F"]["F"]["f"];bench["setup"](m,3,4)
    import datetime as dt
    day=dt.datetime.fromtimestamp(now-2*86400,dt.timezone.utc).strftime("%d.%m.%Y")
    up=dt.datetime.fromtimestamp(now,dt.timezone.utc).strftime("%b %d, %Y")
    body=(f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>Исправления и улучшения от {day} · версия 1.2.3</h3>'
          f'<div>Демонстрационные изменения с {day}.</div><p>1. Повышен лимит суммы на аукционе SIM-карт до 10 млрд VC$; 2. Исправлена работа Item Market.</p><small>Обновлено {up}</small></a>').encode()
    entries,evidence=m.external_parse_help_listing(body,now)
    with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
    m.external_save("official.patchnotes",entries,{},now,help_evidence=evidence);m.editorial_reconcile(now)
    speed=runpy.run_path("tests/test_workspace_speed.py");fix=runpy.run_path("tests/test_workspace_fix_notice_tests.py")
    season=runpy.run_path("tests/test_workspace_season.py");reward=runpy.run_path("tests/test_workspace_reward_reports.py")
    with m.db() as c:
        msg(c,peer,10,now-300,speed["BODY"]);msg(c,peer,20,now-260,fix["BODY"])
        msg(c,peer,30,now-180,season["BODY"]);msg(c,peer,40,now-150,reward["BODY"])
        source(m,c,"fixture_demo_channel",peer-1,now)
        speed_report="Замеры к публикации: https://t.me/arizona_rpcom/10\nНа сервере Drake опубликованы повторные замеры автомобиля «Fixture Racer».\nТрасса:"+speed["BODY"].split("\nТрасса:",1)[1]
        msg(c,peer-1,1,now-50,speed_report.replace("318,5 км/ч; 320 км/ч; 319 км/ч","321 км/ч; 319 км/ч"))
        msg(c,peer-1,2,now-40,fix["REPORT"].replace("/10","/20").replace("ошибки: 0","ошибки: 1"))
        msg(c,peer-1,3,now-30,reward["REPORT"].replace("/10","/40"))
        msg(c,peer-1,4,now-15,"Сбой")
    from cases.research.observed_queue import ObservedQueue
    from cases.research.observed_pilot import pilot_cycle
    queue=ObservedQueue(fixture.path)
    for _ in range(5):pilot_cycle(queue,fixture.discovery,fixture.read,lambda:now,read_admission=fixture.admission)
    # Call actual render but clearly label synthetic data and disable source URLs.
    from editorial_ui import workspace
    renderer=workspace.render
    def preview_render(*args,**kwargs):
        s=renderer(*args,**kwargs)
        s=s.replace("Закрытый локальный стенд · публикация отключена","СИНТЕТИЧЕСКИЙ СТЕНД · без реальных данных · публикация отключена")
        return re.sub(r'href="https?://[^"]+"','href="#" title="Синтетическая ссылка отключена в демо"',s)
    workspace.render=preview_render
    class PreviewPanel(m.Panel):
        def do_GET(self):
            path=urllib.parse.urlsplit(self.path).path
            if path=="/":
                self.send_response(303);self.send_header("Location","/editorial-workspace-v1?section=radar");self.end_headers();return
            if path not in ("/editorial-workspace-v1","/editorial-workspace-context-fixture","/editorial-desk","/editorial-brief"):
                self.send_error(404);return
            return super().do_GET()
        def do_POST(self):
            if self.path not in ("/editorial-workspace-queue","/editorial-workspace-review"):
                self.send_error(403);return
            return super().do_POST()
    return fixture,PreviewPanel

def main():
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=8799);a=p.parse_args()
    if not 1024<=a.port<=65535:raise SystemExit("invalid preview port")
    fixture,handler=prepare()
    try:
        with fixture.m.ThreadingHTTPServer(("127.0.0.1",a.port),handler) as server:
            print(f"ARZ PULSE SYNTHETIC PREVIEW: http://127.0.0.1:{server.server_port}/ | admin / fixture-password",flush=True)
            server.serve_forever()
    except KeyboardInterrupt:pass
    finally:fixture.tearDown()

if __name__=="__main__":main()

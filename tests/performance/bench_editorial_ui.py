"""P40/P49 actual local fixture HTTP + Chromium; no external provider requests."""
import json,runpy,tempfile,threading,os
from pathlib import Path
from playwright.sync_api import sync_playwright
F=runpy.run_path("tests/performance/bench_history.py")
def run(path,route="/editorial-desk",extra=None):
    results=[]
    with tempfile.TemporaryDirectory(prefix="arz-ui-") as root:
        m=F["fixture_app"](root);F["setup"](m,5,10)
        # Long title on source; fixture only. Reconcile from actual row.
        with m.db() as c:
            eid="forum:9000"
            rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        folder=Path(path);folder.mkdir(parents=True,exist_ok=True)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path="/usr/bin/chromium",headless=True)
                for w in (1440,1024,390):
                    p=browser.new_page(viewport=dict(width=w,height=900 if w>390 else 844),http_credentials=dict(username="admin",password="fixture-password"),java_script_enabled=False)
                    p.route("**/*",lambda req:req.continue_() if req.request.url.startswith(f"http://127.0.0.1:{server.server_port}/") else req.abort())
                    for name,link in (("desk",route),("brief",f"/editorial-brief?id=forum%3A9000&revision={rev}")):
                        response=p.goto(f"http://127.0.0.1:{server.server_port}"+link,wait_until="domcontentloaded")
                        assert response.status==200
                        v=p.evaluate("""() => ({viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,links:document.querySelectorAll('a[href]').length,forms:[...document.querySelectorAll('form')].map(f=>({action:f.getAttribute('action'),method:f.getAttribute('method')})),smallTargets:[...document.querySelectorAll('a,button,input,select')].filter(e=>{let b=e.getBoundingClientRect();return b.width>0&&b.height>0&&(b.width<44||b.height<44)}).length})""")
                        v.update(width=w,view=name)
                        p.screenshot(path=str(folder/f"{name}-{w}.png"),full_page=False);results.append(v)
                    p.close()
                browser.close()
        finally:server.shutdown();server.server_close();t.join();m.c.close()
    (folder/"metrics.json").write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n")
    return results
if __name__=="__main__":
    import sys
    print(json.dumps(run(sys.argv[1]),ensure_ascii=False))

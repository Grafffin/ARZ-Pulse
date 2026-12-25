"""P40/P49: real headless-browser checks against an isolated fixture HTTP server.

Requires an already installed Playwright Chromium. Does not install software,
expose a web server, access the internet or use production databases. Report
describes automated layout observations; screenshots still need visual review.
"""
from pathlib import Path
import argparse,json,os,runpy,threading,urllib.parse
from unittest.mock import patch
VIEWPORTS=((1440,900),(1366,768),(1024,768),(390,844),(360,800),(320,640))
ROOT="/editorial-workspace-v1"

def run(out,browser_executable=None):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    report=dict(mode="fixture_http_browser",status="blocked",visual_review_complete=False,production_data=False,external_calls=0,screenshots=[],observations=[],blocked_checks=["V%02d"%i for i in range(1,13)])
    def save():
        (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        return report
    try:from playwright.sync_api import sync_playwright
    except ImportError:
        report["reason"]="playwright_unavailable";return save()
    with sync_playwright() as pw:
        executable=Path(browser_executable or pw.chromium.executable_path)
        if not executable.is_file():
            report["reason"]="chromium_executable_unavailable";return save()
        try:browser=pw.chromium.launch(executable_path=str(executable),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
        except Exception as exc:
            report["reason"]="browser_launch_failed";report["error_type"]=type(exc).__name__;return save()
        T=runpy.run_path("tests/test_workspace_observed_pilot.py")["Pilot"]
        x=T("test_integrated_discovery_admission_two_cycles");x.setUp();m=x.m
        from cases.research.observed_queue import ObservedQueue
        from cases.research.observed_pilot import pilot_cycle
        server=None;t=None;report["status"]="running"
        try:
            q=ObservedQueue(x.path);pilot_cycle(q,x.discover,x.read,lambda:x.now,read_admission=x.admission)
            with m.db() as c:rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9025'").fetchone()[0]
            card=ROOT+"?"+urllib.parse.urlencode(dict(id="forum:9025",revision=rev,q="Fixture",kind="complaint",lane="all",entry="radar"))
            pages={"old_desk":"/editorial-desk","desk":ROOT,"card":card,"radar":ROOT+"?section=radar",
                   "selection":ROOT+"?section=selection","investigations":ROOT+"?section=investigations",
                   "analytics":ROOT+"?section=analytics","sources":ROOT+"?section=sources","empty":ROOT+"?q=NO_FIXTURE_MATCH"}
            server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            base=f"http://127.0.0.1:{server.server_port}"
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                for width,height in VIEWPORTS:
                    context=browser.new_context(viewport=dict(width=width,height=height),http_credentials=dict(username="admin",password="fixture-password"),color_scheme="dark",device_scale_factor=1,service_workers="block")
                    context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
                    page=context.new_page()
                    for name,path in pages.items():
                        response=page.goto(base+path,wait_until="domcontentloaded",timeout=10000)
                        if response is None or response.status!=200:
                            report["observations"].append(dict(route=name,width=width,height=height,http=response.status if response else None,error="route_unavailable"));continue
                        data=page.evaluate("""() => {
                            const d=document.documentElement;
                            const visible=e=>e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden';
                            const nav=[...document.querySelectorAll('nav.nav a')].filter(visible);
                            const overflow=[...document.querySelectorAll('main *')].filter(e=>visible(e)&&e.getBoundingClientRect().right>d.clientWidth+1).slice(0,10).map(e=>e.tagName+'.'+String(e.className));
                            const first=document.querySelector('.listpane .card');
                            return {viewport_width:d.clientWidth,scroll_width:d.scrollWidth,horizontal_overflow:d.scrollWidth>d.clientWidth+1,
                                overflowing_elements:overflow,visible_nav_count:nav.length,first_list_card_in_view: first ? first.getBoundingClientRect().top<innerHeight:null};
                        }""")
                        page.keyboard.press("Tab")
                        data["keyboard_focus"]=page.evaluate("""() => {const e=document.activeElement;return e ? {tag:e.tagName,outline:getComputedStyle(e).outlineStyle,focus_visible:e.matches(':focus-visible')}:null}""")
                        file=f"{name}-{width}x{height}.png";page.screenshot(path=str(out/file))
                        report["screenshots"].append(file);report["observations"].append(dict(route=name,width=width,height=height,http=200,**data))
                    context.close()
            report["status"]="layout_observed_not_visually_reviewed"
            report["overflow_count"]=sum(x.get("horizontal_overflow") is True for x in report["observations"])
            report["route_error_count"]=sum("error" in x for x in report["observations"])
            report["blocked_checks"]=["V01-V07: manual visual acceptance and 200% zoom pending","V08-V12: specialized browser scenarios pending"]
        finally:
            if server:server.shutdown();server.server_close()
            if t:t.join()
            x.tearDown();browser.close()
    return save()

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--out",required=True);parser.add_argument("--browser")
    args=parser.parse_args();print(json.dumps(run(args.out,args.browser),ensure_ascii=False,indent=2))

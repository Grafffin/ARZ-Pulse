"""Fixed synthetic input/label comparison on actual local ingest and pilot.

Labels are read only after the actual detector/queue outputs are collected.
No competitor data or fabricated live precision; target is useful research
admission, not proof of facts. All names, posts, responses and URLs fixtures.
"""
import base64,datetime,hashlib,html,json,os,runpy,tempfile,types
from collections import defaultdict,Counter
from pathlib import Path
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from cases.research.observed_pilot import discover_candidates,read_admission_basis,pilot_cycle
from cases.research.observed_queue import ObservedQueue
from cases.brief.observed_drafts import build_observed_draft
from quality.observed_ranking import read_observed_ranking
F=runpy.run_path("tests/performance/bench_history.py")
S=runpy.run_path("tests/test_workspace_radar_intake.py")
ROOT="https://forum.arizona-rp.com/threads/"
PEER=-1001234567890
INPUT=Path("tests/fixtures/observed_pipeline_inputs.json")
LABELS=Path("tests/fixtures/observed_pipeline_labels.json")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp(now,delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
def paragraph(text):return "".join("<p>"+html.escape(line)+"</p>" for line in text.splitlines())
def data(text,now,delta,visible=None):
 return dict(text_content=text,html_content=paragraph(text) if visible is None else visible,create_date=now+delta)
def prepare(m,rows,now):
 ids={};disabled=set();groups=defaultdict(list)
 for r in rows:
  if r["type"]=="complaint":
   sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["server"]==r["server"] and v["kind"]=="complaint")
   groups[sid].append(r)
   ids[r["id"]]="forum:"+str(r["thread"])
   if r.get("disable_source"):disabled.add(sid)
  elif r["type"] in ("auction_open","auction_result"):ids[r["id"]]="forum:"+str(r["thread"])
  elif r["type"]=="help":ids[r["id"]]="official:"+str(r["article"])
 for sid,rs in groups.items():
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  entries=[(str(r["thread"]),"Fixture case",ROOT+str(r["thread"])+"/",stamp(now,-100),
            r["server"]+" · Жалоба: заявление, не доказанный факт · "+("Закрыта" if r["closed"] else "Открыта")) for r in rs]
  assert m.external_save(sid,entries,{},now)
  with m.db() as c:
   provider=m.EXTERNAL_SPECS[sid][0]
   for r in rs:
    tid=str(r["thread"]);orig=str(r["thread"]*10+1);reply=str(r["thread"]*10+2) if r["closed"] else ""
    status="Закрыта" if r["closed"] else "Открыта"
    c.execute("""INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(tid,sid,provider,1,"Fixture case","done" if reply else "thread",now,now,orig,reply,status,stamp(now,-200) if reply else "",ROOT+tid+"/post-"+reply if reply else "","В тексте: решение требует проверки" if reply else ""))
    if r.get("original"):m.knowledge_forum_ingest(c,provider,tid,orig,1,"original_statement",data(r["original"],now,-500,r.get("original_html")),now)
    for i,body in enumerate(r.get("replies",[])):
     d=data(body,now,-200)
     token=m.knowledge_forum_ingest(c,provider,tid,reply,1,"reply_statement",d,now-(len(r["replies"])-i-1))
     label,comparison=m.forum_reply_representation(d["text_content"],d["html_content"])
     m.forum_case_reply_store(c,token,d,"same",comparison,now)
     c.execute("UPDATE forum_details SET reply_label=? WHERE thread_id=?",(label,tid))
    m.editorial_mark_post(c,provider,tid,now)
 opening=[r for r in rows if r["type"]=="auction_open"]
 if opening:
  sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["kind"]=="auction")
  assert m.external_save(sid,[(str(r["thread"]),"Fixture аукцион",ROOT+str(r["thread"])+"/",stamp(now,-100),"Drake · Аукционная тема · Открыта") for r in opening],{},now)
  with m.db() as c:
   provider=m.EXTERNAL_SPECS[sid][0]
   for r in opening:
    tid=str(r["thread"]);pid=str(r["thread"]*10+1)
    c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,'Открыта')",(tid,sid,provider,1,"Fixture auction",now,now,pid))
    m.knowledge_forum_ingest(c,provider,tid,pid,1,"original_statement",data(r["body"],now,-600),now);m.editorial_mark_post(c,provider,tid,now)
 results=[r for r in rows if r["type"]=="auction_result"]
 if results:
  sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v["kind"]=="result")
  raw=json.dumps(dict(status="success",data=[dict(thread_id=r["thread"],title="Аукцион · игровой объект",url=ROOT+str(r["thread"])+"/post-"+str(r["post"]),snippet="Аукцион завершён.",create_date=now-20) for r in results]))
  entries=m.external_forum_results(raw,server=m.EXT_FORUM_CONFIG[sid]["server"])
  assert m.external_save(sid,entries,{},now)
  response={}
  with m.db() as c:
   # The real baseline enqueues a bounded first result. Explicitly exercise
   # the existing local enqueue function for the other fixture observations;
   # these keys are already present and no new search request is made.
   for entry in entries:m.external_auction_enqueue(c,sid,[entry],False,now)
   for r in results:
    if r["body"] is None:c.execute("UPDATE auction_checks SET due=? WHERE post_id=?",(now+3600,str(r["post"])));continue
    body=r["body"];pid=r["post"];tid=r["thread"]
    response[str(pid)]=dict(id=pid,url=ROOT+str(tid)+"/post-"+str(pid),thread=dict(id=tid,is_closed=True),create_date=now-20,text_content=body,html_content=r.get("html",paragraph(body)))
  calls=[]
  def fake(url,key):
   pid=url.rsplit("/",1)[-1]
   if pid not in response:raise AssertionError("unexpected fixture external lookup")
   calls.append(pid);return (200,{},json.dumps(dict(status="success",data=response[pid])))
  with patch.object(m,"external_forum_reserve",lambda n:("ok",n)),patch.object(m,"external_forum_request",fake):
   for _ in response:assert m.external_auction_tick(now,allow_backfill=False)
  assert len(calls)==len(response) and len(set(calls))==len(response)
 helps=[r for r in rows if r["type"]=="help"]
 if helps:
  day=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).strftime("%d.%m.%Y")
  updated=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime("%b %d, %Y")
  page=""
  for r in helps:
   page+=f'<a href="/hc/arizona-rp/articles/{r["article"]}-fixture"><h3>Исправления и улучшения от {day}</h3>'
   if r.get("body"):page+=f'<div>Список изменений, которые доступны на всех серверах с {day}.</div><p>{html.escape(r["body"])}</p><small>Обновлено {updated}</small>'
   page+='</a>'
  entries,evidence=m.external_parse_help_listing(page.encode(),now)
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
  assert m.external_save("official.patchnotes",entries,{},now,help_evidence=evidence)
 stories=[r for r in rows if r["type"]=="story"]
 if stories:
  h=m.EDITORIAL_OFFICIAL_TG_HANDLE
  item=dict(id="tg:"+h,platform="tg",handle=h,url="https://t.me/"+h,status="active_verified",ingest_mode="public_posts_only")
  with m.db() as c:
   c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,PEER,now))
   c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(PEER,h))
   c.execute("INSERT INTO catalog VALUES(?,?,?)",(item["id"],"tg",json.dumps(item)))
   assert m.official_tg_observe(c,h,PEER,PEER,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
   for i,r in enumerate(stories):
    c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(PEER,r["mid"],now-100+i,r["body"]))
    c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(PEER,r["mid"]))
   m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
   for r in stories:
    key=c.execute("SELECT sm.story_id FROM knowledge_story_members sm JOIN knowledge_documents d ON d.doc_id=sm.doc_id WHERE d.peer=? AND d.message_id=?",(PEER,r["mid"])).fetchall()
    ids[r["id"]]="story:"+key[0][0] if len(key)==1 else None
 for _ in range(10):
  m.editorial_reconcile(now)
  with m.db() as c:
   if not c.execute("SELECT count(*) FROM editorial_dirty").fetchone()[0]:break
 with m.db() as c:
  for sid in disabled:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(sid,))
  # Synthetic referring channel: exact corrected complaint, ordinary topic,
  # unresolved thread. No auction or official-event pointer to rescue policy.
  S["source"](m,c,"fixture_control_own",-1001000000041,now)
  first=next(r for r in rows if r["type"]=="complaint" and len(r.get("replies",[]))==2)
  S["message"](c,-1001000000041,1,now,ROOT+str(first["thread"])+"/post-"+str(first["thread"]*10+2))
  S["message"](c,-1001000000041,2,now,"https://forum.arizona-rp.com/threads/999999999/")
 return ids

def collect(cohort):
 raw=json.loads(INPUT.read_text());assert raw["synthetic"] is True
 rows=raw["cohorts"][cohort]
 # No ground truth labels enter fixture input or detector.
 assert all(not ({"review","summary","stage","reason","predicted"}&set(r)) for r in rows)
 with tempfile.TemporaryDirectory() as root:
  m=F["fixture_app"](root);now=F["NOW"]
  try:
   with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":"local-db-fixture-v1"}):
    ids=prepare(m,rows,now);q=ObservedQueue(m.DATA/"workspace-observed-queue-fixture.db")
    def snap(fn,*args):
     with m.workspace_read_db() as c:
      m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
      return fn(m,c,*args)
    def read(key,now):return snap(read_current_basis,key,now)
    def discovery(excluded,now,limit):return snap(discover_candidates,now,excluded,limit)
    def admission(lead,now):return snap(read_admission_basis,lead,now)
    with m.workspace_read_db() as c:
     m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
     ranking=read_observed_ranking(m,c,now,include_pool=True)
    by={r["event_id"]:r for r in ranking["internal_qualified_pool"]}
    legacy={r["event_id"] for r in ranking["legacy_visible"]}
    chosen={r["event_id"] for r in ranking["top"]}
    cycles=[]
    for _ in range(5):
     v=pilot_cycle(q,discovery,read,lambda:now,worker_limit=5,read_admission=admission);cycles.append(v)
     if not v["admitted"] and v["worker_states"]=={"idle":1}:break
    admitted={x["case_key"] for x in q.cases(50)}
    findings=[]
    for fixture_id,key in ids.items():
     ranked=by.get(key);basis=read(key,now) if key else None
     draft=build_observed_draft(basis["card"],basis["dependencies"]) if basis else None
     findings.append(dict(id=fixture_id,legacy_visible=key in legacy,qualified=ranked is not None,top=key in chosen,
                          queued=key in admitted,has_current_card=bool(basis),has_attributed_summary=bool(draft and draft["state"]=="research_summary" and draft["sentences"]),
                          priority=ranked["priority"] if ranked else None,conflict=bool(ranked and ranked["conflict"]),
                          publication_ready=bool(draft and draft["publication_ready"])))
    assert not any(x["publication_ready"] for x in findings)
    assert all(v["external_calls"]==0 for v in cycles)
    return findings,dict(cycles=len(cycles),unique_admissions=len(admitted),candidate_pool=ranking["candidate_pool"],qualified=ranking["qualified"],top_count=len(ranking["top"]))
  finally:m.c.close()

def evaluate(cohort):
 findings,activity=collect(cohort) # independent output generated first
 labels=json.loads(LABELS.read_text());assert labels["synthetic"] is True
 truth={r["id"]:r for r in labels["cohorts"][cohort]}
 assert set(truth)=={r["id"] for r in findings}
 def counts(field,target):
  positive={k for k,v in truth.items() if v[target]}
  predicted={r["id"] for r in findings if r[field]}
  return dict(expected=len(positive),found=len(predicted&positive),misses=sorted(positive-predicted),extra=sorted(predicted-positive),predicted=len(predicted))
 losses=Counter()
 for r in findings:
  if truth[r["id"]]["review"] and not r["queued"]:
   reason="no_current_card" if not r["has_current_card"] else "no_supported_statement" if not r["qualified"] else "selection_policy_or_admission"
   losses[reason]+=1
 return dict(schema="observed_pipeline_fixed_fixture_evaluation.v1",cohort=cohort,inputs_sha256=sha(INPUT),labels_sha256=sha(LABELS),
  mode="synthetic_local_actual_ingest",labels_not_passed_to_detector=True,not_externally_blinded=True,competitor_data_used=False,target=labels["target"],
  old_desk=counts("legacy_visible","review"),new_qualification=counts("qualified","review"),new_top=counts("top","review"),pilot_admission=counts("queued","review"),attributed_summary=counts("has_attributed_summary","summary"),
  correction_admission=next((x["queued"] for x in findings if truth[x["id"]]["stage"]=="correction"),None),
  first_miss_reasons=dict(sorted(losses.items())),activity=activity,results=findings,publication_ready=False,live_accuracy_known=False)
if __name__=="__main__":
 import argparse
 p=argparse.ArgumentParser();p.add_argument("cohort",choices=("diagnostic_a","holdout_b"));a=p.parse_args()
 print(json.dumps(evaluate(a.cohort),ensure_ascii=False,indent=2))

"""Fixed synthetic edit/noise comparison on actual local ingest/read paths.

The baseline is the previous 'any observed edit' scheduling criterion, not
a competitor or a live accuracy estimate. Cases and labels are fixed below.
"""
import json,runpy,tempfile,time,statistics
from cases.brief.observed import read_complaint_dto
from quality.observed_ranking import score_observed
F=runpy.run_path("tests/performance/bench_history.py")
CASES=[
 ("new_outcome","Жалоба принята.","Жалоба отклонена.",True,"same_date"),
 ("new_penalty","Наказание выдано верно.","Наказание снято.",True,"same_date"),
 ("new_review","Жалоба отклонена.","Жалоба рассматривается.",False,"same_date"),
 ("new_accepted","Жалоба отклонена.","Жалоба одобрена.",True,"same_date"),
 ("alias","Жалоба принята.","Жалоба одобрена.",False,"same_date"),
 ("punctuation","Жалоба принята.","Жалоба принята!",False,"same_date"),
 ("punctuation_penalty","Наказание выдано верно.","Наказание выдано верно!",False,"same_date"),
 ("not_recognized","Жалоба принята.","Наказание сняли.",False,"same_date"),
 ("greeting_only","Жалоба принята.","Спасибо.",False,"same_date"),
 ("source_date_shift","Жалоба принята.","Жалоба отклонена.",False,"changed_date"),
 ("other_post","Жалоба принята.","Жалоба отклонена.",False,"other_post"),
 ("identical_retry","Жалоба принята.","Жалоба принята.",False,"same_date")
]
def run():
 with tempfile.TemporaryDirectory() as td:
  m=F["fixture_app"](td);now=F["NOW"];F["setup"](m,len(CASES),2)
  try:
   with m.db() as c:
    for i,(_,a,b,_,mode) in enumerate(CASES):
     thread=str(9000+i);post=str(910001+i*100)
     for idx,body in enumerate((a,b)):
      pid=post if idx==0 or mode!="other_post" else str(int(post)+50)
      data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=now-999+(1 if idx and mode=="changed_date" else 0))
      token=m.knowledge_forum_ingest(c,"forum_thread",thread,pid,1,"reply_statement",data,now+idx+1)
      m.forum_case_reply_store(c,token,data,"same","same_label",now+idx+1)
      m.editorial_mark_post(c,"forum_thread",thread,now+idx+1)
   end=now+2;m.editorial_reconcile(end)
   findings=[];times=[]
   with m.workspace_read_db() as c:
    m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
    for i,(tag,_,__,expected,mode) in enumerate(CASES):
     key="forum:"+str(9000+i);rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(key,)).fetchone()[0]
     begin=time.perf_counter();card=read_complaint_dto(m,c,key,rev,end);score=score_observed(card,end);times.append((time.perf_counter()-begin)*1000)
     # Prior version used any observed exact source/date edit for novelty,
     # even with no comparable typed current statement.
     old=bool(card.get("change"))
     new=bool(score and score["priority"]=="correction_review")
     findings.append(dict(case=tag,expected=expected,old_edit_hint=old,new_typed_hint=new,
          semantic_state=(card["change"] or {}).get("semantic_state"),current_conflict=bool(score and score["conflict"])))
   def metrics(field):
    return dict(true_hints=sum(x[field] and x["expected"] for x in findings),noise_hints=sum(x[field] and not x["expected"] for x in findings),
      missed_expected=sum(not x[field] and x["expected"] for x in findings))
   out=dict(mode="fixed_synthetic_actual_ingest",cases=len(findings),expected=sum(x["expected"] for x in findings),
      previous_criterion="any_exact_source_edit_or_date_change",previous=metrics("old_edit_hint"),current=metrics("new_typed_hint"),
      findings=findings,median_card_and_rank_ms=round(statistics.median(times),3),
      real_accuracy_known=False,external_calls=0,publication_ready=False)
   assert out["current"]["noise_hints"]==0 and out["current"]["missed_expected"]==0,out
   return out
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))

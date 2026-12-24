import copy,runpy,unittest
from cases.brief.dependencies import digest
from radar_v1.rules.video import video_pointer
from radar_v1.rules.discussion import episode_review,correction_review,discussion_summary
f=runpy.run_path("tests/events/test_source_links.py");record=f["record"];observation=f["observation"];N=f["NOW"]
def seal(d):d["digest"]=digest({k:v for k,v in d.items() if k!="digest"});return d
def pair():
 a=record("youtube","yt.synthetic","abcdefghijk","https://www.youtube.com/watch?v=abcdefghijk")
 b=record("forum","forum.synthetic","101","https://forum.arizona-rp.com/threads/101/")
 return a,b,observation(a,b,"youtube_forum_citation")
def episode(a,o,**kw):
 x=dict(mode="synthetic",video_ref=o["source"],source_url=a["url"],start_ms=1000,end_ms=5000,duration_ms=6000,content_token="a"*64,role="commentator",role_ref=a["signal"]["evidence_refs"][0],authorized=True);x.update(kw);return seal(x)
def context(o,e,**kw):
 x=dict(mode="synthetic",video_ref=o["source"],content_token=e["content_token"],before_start_ms=0,after_end_ms=6000,modality="statement",statement="В игровом меню появились изменения",speaker_role=e["role"],role_ref=e["role_ref"]);x.update(kw);return seal(x)
def correction_pair():
 a=record("telegram","tg.synthetic","16","https://t.me/synthetic_channel/16",pub=999500)
 b=record("telegram","tg.synthetic","15","https://t.me/synthetic_channel/15",pub=999000)
 o=observation(a,b,"telegram_direct_reply")
 p=seal(dict(mode="synthetic",kind="corrects",source_ref=o["source"],target_ref=o["target"],source_episode="fixture:episode",target_episode="fixture:episode",explicit_link=b["url"],evidence_ref=o["evidence_ref"]))
 old=seal(dict(mode="synthetic",source_ref=o["target"],evidence_ref=b["signal"]["evidence_refs"][0],episode_id="fixture:episode",subject_object="fixture:object",field="available",value="да",negated=False))
 new=seal(dict(old,source_ref=o["source"],evidence_ref=a["signal"]["evidence_refs"][0],negated=True))
 return a,b,o,p,old,new
def signals(n=3):
 rows=[]
 for i in range(n):
  rows.append(dict(schema_version="signal.v1",source_id=f"fixture:channel{i}",message_id="1",revision=1,status="active",
   published_at=N-20,observed_at=N-5,server={"world":"pc","key":"fixture"},origin_group="fixture:one",text_hash="a"*64,evidence_refs=[f"evd:row{i}"],hype_score=0,modality="reported"))
 return rows
def refs(rows):return [{k:r[k] for k in ("source_id","message_id","revision")} for r in rows]
class DiscussionMatrix(unittest.TestCase):
 def test_J01_five(self):
  for case in range(5):
   a,b,o=pair()
   if case==1:b["signal"]["server"]["key"]="other"
   elif case==2:o["citation_url"]="https://forum.arizona-rp.com/threads/102/"
   elif case==3:a["current"]=False
   elif case==4:o["checked_at"]=N-10000
   with self.subTest(case=case):
    x=video_pointer(a,b,o,now=N);self.assertEqual(x["state"]=="pointer_only",case==0);self.assertFalse(x["content_verified"])
 def test_J02_five(self):
  a,b,o=pair();e=episode(a,o)
  scenarios=[(e,context(o,e),True,"bound context"),(episode(a,o,authorized=False),context(o,e),False,"no permission"),(e,context(o,e,after_end_ms=5000),False,"after context missing"),(e,context(o,e,modality="joke"),False,"joke"),(e,context(o,e,role_ref="evd:unknown"),False,"role missing")]
  for ep,c,expected,name in scenarios:
   with self.subTest(name=name):
    x=episode_review(a,b,o,now=N,episode=ep,context=c);self.assertEqual(x["rule"]=="J02",expected);self.assertFalse(x["content_verified"])
 def test_J03_five(self):
  a,b,o,p,old,new=correction_pair()
  scenarios=[(p,old,new,True,"exact negation change"),(seal(dict(p,target_episode="fixture:other")),old,new,False,"wrong episode"),(p,old,seal(dict(new,field="other")),False,"different fact"),(p,old,seal(dict(new,negated=False)),False,"no change"),(p,old,seal(dict(new,evidence_ref="evd:bad")),False,"wrong evidence")]
  for proof,prior,changed,expected,name in scenarios:
   with self.subTest(name=name):
    x=correction_review(a,b,o,now=N,proof=proof,old_claim=prior,new_claim=changed);self.assertEqual(x["rule"]=="J03",expected);self.assertFalse(x["claim_verified"])
  x=correction_review(a,b,o,now=N,proof=p,old_claim=old,new_claim=new);self.assertTrue(x["new_value"]["negated"])
 def test_J04_five(self):
  base=signals();unknown=copy.deepcopy(base)
  for r in unknown:r["origin_group"]=None
  cross=copy.deepcopy(base);cross[0]["server"]["key"]="other"
  scenarios=[(base,refs(base),"evd:row0",True,1,"copies"),(unknown,refs(unknown),"evd:row0",True,0,"unknown origins"),(base,refs(base),"evd:missing",False,0,"missing basis"),(cross,refs(cross),"evd:row0",False,0,"cross scope"),(base,refs(base)+[dict(source_id="fixture:missing",message_id="1",revision=1)],"evd:row0",False,0,"stale membership")]
  for s,m,b,expected,groups,name in scenarios:
   with self.subTest(name=name):
    x=discussion_summary(s,[],now=N,event_members=m,basis_ref=b);self.assertEqual(x["rule"]=="J04",expected);self.assertEqual(x["known_origin_count"],groups);self.assertIsNone(x["reaction_percentile"])
  x=discussion_summary(base,[],now=N,event_members=refs(base),basis_ref="evd:row0");self.assertEqual(x["copy_count"],2);self.assertEqual(x["pace_per_hour"],4)
if __name__=="__main__":unittest.main()

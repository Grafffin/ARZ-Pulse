import unittest
from cases.brief.dependencies import digest
from radar_v1.rules.official_evidence import official_policy
N=1798104600
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def row(rev,kind,payload,*,date=N-5,authority=True,previous=None,scope="pc:fixture"):
 return seal(dict(mode="synthetic",scope=scope,story_id="fixture:event",revision=rev,kind=kind,date=date,source_ref=f"fixture:notice{rev}",authority_ref=f"fixture:role{rev}" if authority else None,previous_ref=previous,payload=payload))
def teaser(**kw):return row(1,"teaser",dict(media_ref="fixture:media",observation="shown",hinted_name="Игровая акция"),**kw)
def announce(*,start=N-100,end=N+100,**kw):
 return row(1,"announcement",dict(start=start,end=end,timezone_offset_min=180,eligibility={"op":">=","value":3},action="Открыть игровое меню",guarantee=None),date=min(start,N-100),**kw)
def launch(**kw):
 return row(2,"started",dict(announcement_ref="fixture:notice1",start=N-100),**kw)
def patch(*,n=5,**kw):
 return row(1,"patchnote",dict(changes=[dict(id=f"fixture:change{i}",impact=i,statement_ref=f"fixture:statement{i}",summary=f"Изменение {i}") for i in range(n)]),**kw)
def cards(rows,level=3):return official_policy(rows,now=N,player_level=level)["cards"]
def has(rows,code):return any(code in c.get("rules",[]) for c in cards(rows))
class OfficialMatrix(unittest.TestCase):
 def test_F01_five(self):
  a=teaser();b=teaser(authority=False);c=teaser(date=N+1)
  d=row(1,"teaser",dict(media_ref=None,observation="shown",hinted_name="Не подтверждено"))
  e=row(1,"teaser",dict(media_ref="fixture:media",observation="hinted",hinted_name=None))
  for rows,expected,name in [([a],True,"shown"),([b],False,"authority"),([c],False,"future"),([d],True,"no media hint only"),([e],True,"hinted")]:
   with self.subTest(name=name):self.assertEqual(has(rows,"F01"),expected)
  self.assertIsNone(cards([a])[0]["teaser"]["release_date"])
  self.assertEqual(cards([d])[0]["teaser"]["observation"],"hinted")
  self.assertIsNone(cards([d])[0]["teaser"]["hinted_name"])
 def test_F03_five(self):
  a=announce();b=launch()
  wrong=row(2,"started",dict(announcement_ref="fixture:other",start=N-100))
  scenarios=[([a,b],True,"start verified fixture"),([a],False,"announced only"),([a,wrong],False,"wrong reference"),([a,launch(authority=False)],False,"authority"),([announce(end=N-1),b],False,"expired")]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"F03"),expected)
  x=cards([a,b])[0];self.assertTrue(x["eligible"]);self.assertEqual(x["remaining_seconds"],100);self.assertIsNone(x["terms"]["guarantee"])
  correction=row(3,"correction",dict(start=None,end=None,eligibility={"op":">","value":3},action=None,guarantee=None,reason="Порог изменён"),previous="fixture:notice2")
  y=cards([a,b,correction])[0];self.assertFalse(y["eligible"]);self.assertTrue(y["previous_eligible"]);self.assertTrue(cards([a,b,correction],4)[0]["eligible"])
 def test_F05_five(self):
  a=patch()
  bad=row(1,"patchnote",dict(changes=[dict(id="fixture:one",impact=3,statement_ref="",summary="Без документа")]))
  duplicate=row(1,"patchnote",dict(changes=[dict(id="fixture:one",impact=3,statement_ref="fixture:a",summary="A"),dict(id="fixture:one",impact=5,statement_ref="fixture:b",summary="B")]))
  scenarios=[([a],True,"single parent"),([patch(authority=False)],False,"authority"),([bad],False,"bad evidence"),([duplicate],False,"duplicate conflict"),([patch(n=2)],True,"two changes")]
  for rows,expected,name in scenarios:
   with self.subTest(name=name):self.assertEqual(has(rows,"F05"),expected)
  self.assertEqual([x["impact"] for x in cards([a])[0]["changes"]],[4,3,2,1])
  self.assertEqual(len(cards([a,a])),1)
 def test_cancel_and_bound_correction(self):
  a=announce();b=launch()
  c=row(3,"cancelled",dict(reason="Отменено"),previous="fixture:notice2")
  self.assertEqual(cards([a,b,c])[0]["state"],"cancelled")
  d=row(3,"correction",dict(start=None,end=N+500,eligibility=None,action=None,guarantee=None,reason="Перенос"),previous="fixture:other")
  self.assertEqual(cards([a,b,d])[0]["state"],"conflict")
if __name__=="__main__":unittest.main()

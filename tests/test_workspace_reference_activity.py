import unittest
from editorial_ui.radar_reference_activity import activity
N=1798142400
A="https://forum.arizona-rp.com/threads/100/post-101"
B="https://forum.arizona-rp.com/threads/100/post-102"
C="https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture"
def citation(target,key,revision=1,relationship="same_known_post",conflict=False):
 return dict(target_url=target,case_key=key,case_revision=revision,relationship=relationship,case_conflict=conflict)
def row(mid,stamp,citations,channel="fixture_alpha"):
 return dict(url=f"https://t.me/{channel}/{mid}",source_date=stamp,revision=1,citations=citations)
class ReferenceActivity(unittest.TestCase):
 def test_different_posts_and_revision_never_merge(self):
  a=citation(A,"forum:100");b=citation(B,"forum:100");old=citation(A,"forum:100",2);help=citation(C,"official:123456",relationship="exact_official_card_reference")
  rows=[row(1,N-601,[a,b,a]),row(2,N-600,[a,help]),row(3,N-300,[b,help]),row(4,N-10,[old])]
  d=activity(rows,N,900,limited=False);self.assertEqual(d["repeated_target_count"],3)
  groups={g["target_url"]:g for g in d["groups"]}
  self.assertEqual(groups[A]["message_count"],2);self.assertEqual(groups[A]["channel_count"],1)
  self.assertEqual([x["observed_count"] for x in groups[A]["intervals"]],[2,0,0])
  self.assertEqual(groups[A]["case_revision"],1)
  self.assertEqual(groups[B]["message_count"],2);self.assertEqual(groups[C]["message_count"],2)
  self.assertFalse(any(g["event_merge_allowed"] or g["independent_confirmation"] for g in groups.values()))
 def test_unknown_wrong_case_bounds_and_limit(self):
  wrong=citation(A,"forum:200");unknown=citation(A,None,relationship="current_case_missing");root=citation("https://forum.arizona-rp.com/threads/100/","forum:100",relationship="same_thread_reference")
  d=activity([row(i,N,[wrong,unknown,root]) for i in range(1,3)],N,900,limited=False)
  self.assertFalse(d["groups"])
  rows=[]
  for i in range(1,22):
   t=f"https://forum.arizona-rp.com/threads/{i}/post-1";c=citation(t,f"forum:{i}")
   rows.extend([row(i*2,N,[c]),row(i*2+1,N-1,[c])])
  d=activity(rows,N,900,limited=True);self.assertEqual(d["repeated_target_count"],21);self.assertEqual(len(d["groups"]),20);self.assertTrue(d["group_limit_reached"]);self.assertTrue(d["source_sample_limited"])
 def test_pointer_bounds_and_expired_window(self):
  a=citation(A,"forum:100",conflict=True)
  rows=[row(i,N-i,[a]) for i in range(1,13)]+[row(20,N-900,[a]),row(21,N+1,[a])]
  d=activity(rows,N,900,limited=False);g=d["groups"][0]
  self.assertEqual(g["message_count"],12);self.assertEqual(len(g["pointers"]),5);self.assertTrue(g["pointers_truncated"]);self.assertTrue(g["case_conflict"])
if __name__=="__main__":unittest.main()

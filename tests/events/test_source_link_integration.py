import copy
import unittest
from events import EventStore
from events.source_links import verify_source_link
from test_source_links import record, observation, NOW

class Integration(unittest.TestCase):
    def test_exact_link_revision_invalidation(self):
        a=record("telegram","tg.synthetic","16","https://t.me/synthetic_channel/16",origin="origin.shared")
        b=record("telegram","tg.synthetic","15","https://t.me/synthetic_channel/15",origin="origin.shared")
        st=EventStore()
        st.ingest(a["signal"],now=NOW);st.ingest(b["signal"],now=NOW)
        link=verify_source_link(a,b,observation(a,b,"telegram_direct_reply"),now=NOW)
        self.assertEqual(link["status"],"eligible")
        result=st.merge(**link["merge_args"])
        self.assertEqual(result["status"],"merged",result)
        self.assertEqual(st.merge(**link["merge_args"])["status"],"duplicate")
        edited=copy.deepcopy(a["signal"])
        edited.update(revision=2,status="edited",observed_at=NOW,evidence_refs=["evd:rev2"])
        st.ingest(edited,now=NOW)
        self.assertNotEqual(st.merge(**link["merge_args"])["status"],"merged")

if __name__=="__main__":unittest.main()

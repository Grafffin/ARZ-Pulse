import copy
import unittest
from events import EventStore
from events.source_links import verify_source_link
from test_source_links import record, observation, NOW

class Integration(unittest.TestCase):
    def test_exact_link_revision_invalidation(self):
        a=record("youtube","yt.synthetic","abcdefghijk","https://www.youtube.com/watch?v=abcdefghijk",origin="origin.shared")
        b=record("forum","forum.synthetic","101","https://forum.arizona-rp.com/threads/101/",origin="origin.shared")
        st=EventStore()
        st.ingest(a["signal"],now=NOW);st.ingest(b["signal"],now=NOW)
        link=verify_source_link(a,b,observation(a,b,"youtube_forum_citation"),now=NOW)
        self.assertEqual(link["status"],"eligible")
        result=st.merge(**link["merge_args"])
        self.assertEqual(result["status"],"merged",result)
        self.assertEqual(st.merge(**link["merge_args"])["status"],"duplicate")
        edited=copy.deepcopy(a["signal"])
        edited.update(revision=2,status="edited",observed_at=NOW,evidence_refs=["evd:rev2"])
        st.ingest(edited,now=NOW)
        self.assertNotEqual(st.merge(**link["merge_args"])["status"],"merged")

if __name__=="__main__":unittest.main()

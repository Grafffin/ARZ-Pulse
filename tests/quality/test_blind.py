import unittest
from quality.blind import prepare

def sample():
    return {"method":"q2_bounded_read_only_sample_v1","items":[dict(item_id="sample:"+"a"*24,kind="complaint",source_gate="reply_available",thread_state="closed",
        links=[dict(url="https://forum.arizona-rp.com/threads/123/",date="2026-12-24",date_kind="listing_label_not_event_date")],
        observations=[dict(url="https://forum.arizona-rp.com/threads/123/post-456",date="2026-12-24T12:00:00Z",date_kind="source_post_date",facts=[{"value":"DO_NOT_SHOW_MODEL"}])])]}
class Blind(unittest.TestCase):
    def test_strip_prediction_and_fact(self):
        x=prepare(sample())
        self.assertNotIn("reply_available",repr(x));self.assertNotIn("DO_NOT_SHOW_MODEL",repr(x));self.assertNotIn("closed",repr(x).split("instructions")[0])
        self.assertTrue(all(x["labels"][0][k] is None for k in ("true_event","newsworthy","usable")))
        self.assertEqual(len(x["review"][0]["sources"]),2)
    def test_unrelated_and_nonpublic(self):
        for url in ("https://forum.arizona-rp.com/threads/999/post-456","https://example.com/private"):
            s=sample();s["items"][0]["observations"][0]["url"]=url
            with self.assertRaises(ValueError):prepare(s)
    def test_duplicates(self):
        s=sample();s["items"]*=2
        with self.assertRaises(ValueError):prepare(s)
if __name__=="__main__":unittest.main()

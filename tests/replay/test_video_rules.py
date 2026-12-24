import unittest,runpy
from radar_v1.rules.video import video_pointer
from cases.brief.dependencies import digest
f=runpy.run_path("tests/events/test_source_links.py");record=f["record"];observation=f["observation"];N=f["NOW"]
class Video(unittest.TestCase):
    def test_pointer_and_bounds(self):
        a=record("youtube","yt.synthetic","abcdefghijk","https://www.youtube.com/watch?v=abcdefghijk")
        b=record("forum","forum.synthetic","101","https://forum.arizona-rp.com/threads/101/")
        o=observation(a,b,"youtube_forum_citation")
        self.assertEqual(video_pointer(a,b,o,now=N)["state"],"pointer_only")
        e=dict(mode="synthetic",video_ref=o["source"],source_url=a["url"],start_ms=1000,end_ms=5000,duration_ms=6000,content_token="a"*64,role="official_speaker",role_ref="evd:unknown",authorized=True);e["digest"]=digest(e)
        x=video_pointer(a,b,o,now=N,episode=e)
        self.assertEqual(x["state"],"fixture_episode_pointer");self.assertFalse(x["content_verified"]);self.assertIsNone(x["speaker_role"])
        e["end_ms"]=7000;e["digest"]=digest({k:v for k,v in e.items() if k!="digest"})
        self.assertEqual(video_pointer(a,b,o,now=N,episode=e)["state"],"pointer_only")
        b["signal"]["server"]["key"]="another";self.assertEqual(video_pointer(a,b,o,now=N)["state"],"blocked")
if __name__=="__main__":unittest.main()

import json
from pathlib import Path
import tempfile
import unittest
import video_radar as v

class RadarTest(unittest.TestCase):
    def test_timing(self):
        for words in [[{"start":-1,"end":2,"word":"патч"}],
                      [{"start":1,"end":99,"word":"патч"}],
                      [{"start":2,"end":2.1,"word":"A"},{"start":1,"end":2,"word":"B"}]]:
            with self.assertRaises(ValueError):v.validate_words(words,30)
    def test_no_news(self):
        self.assertEqual(v.candidates(v.validate_words([{"start":0,"end":1,"word":"Привет"}],30),30),[])
    def test_two_far_events(self):
        words=v.validate_words([{"start":4,"end":5,"word":"аукцион","probability":.9},
            {"start":160,"end":161,"word":"обновление","probability":.4}],200)
        hits=v.candidates(words,200)
        self.assertEqual(len(hits),2)
        self.assertEqual(hits[0]["topics"],["аукцион"])
        self.assertTrue(hits[1]["low_confidence"])
        self.assertLess(hits[0]["end"],hits[1]["start"])
    def test_case_experiment(self):
        words=v.validate_words([{"start":10+i*.5,"end":10.4+i*.5,"word":w,"probability":.85}
                                for i,w in enumerate("за 5000 кейсов было потрачено 50 миллиардов".split())],60)
        hits=v.candidates(words,60)
        self.assertEqual(len(hits),1)
        self.assertIn("итоги игрового эксперимента",hits[0]["topics"])
        self.assertIn("затраты и прибыль",hits[0]["topics"])
        self.assertLess(hits[0]["start"],10)
        self.assertGreater(hits[0]["end"],13)
    def test_real_render(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/"source.mp4"; words=root/"words.json"; out=root/"job"
            v.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=160x90:rate=15",
                   "-f","lavfi","-i","sine=frequency=440:sample_rate=16000","-t","24",
                   "-c:v","libx264","-c:a","aac",str(source)],60)
            words.write_text(json.dumps([{"start":10.2,"end":10.6,"word":"аукцион","probability":.91}]))
            result=v.scan(source,out,"owner",words_path=words)
            self.assertEqual(len(result["candidates"]),1)
            self.assertEqual(result["candidates"][0]["start"],2.2)
            exported=root/"clip.mp4"
            meta=v.clip(source,out/"review.json",1,exported)
            self.assertAlmostEqual(meta["actual_duration"],20.4,delta=.5)
            self.assertTrue(v.probe(exported)[1])
            with self.assertRaises(ValueError):v.clip(source,out/"review.json",1,exported)
            with self.assertRaises(ValueError):v.clip(source,out/"review.json",99,root/"bad.mp4")
            review=result.copy();review["input_sha256"]="wrong"
            (root/"wrong.json").write_text(json.dumps(review))
            with self.assertRaises(ValueError):v.clip(source,root/"wrong.json",1,root/"bad.mp4")
            with self.assertRaises(ValueError):v.scan(source,root/"denied","unknown",words_path=words)
if __name__=="__main__":unittest.main()
